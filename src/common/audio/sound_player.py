import logging
from collections import deque
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtMultimedia import QAudioDevice, QSoundEffect

from src.common.audio.sound_effect import SoundEffect

_logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _PendingPlay:
    """等待空闲发声单元的播放请求。

    Attributes:
        volume: 归一化音量，范围 0.0-1.0。
        protected: 队列满时是否优先保留（扫码失败等关键反馈）。
    """

    volume: float
    protected: bool = False


class _EffectChannel:
    """单个音效文件的并发播放通道。

    通道维护一组已预加载的 ``QSoundEffect`` 作为发声单元：有空闲单元时立即发声，
    全部占用时按先入先出顺序排队，待任一单元播放结束后自动出队。
    播放中的单元不会被后续请求抢占或截断。
    """

    def __init__(
        self,
        players: list[QSoundEffect],
        queue_limit: int,
    ) -> None:
        """绑定发声单元并监听播放状态。

        Args:
            players: 已预加载同一音效文件的发声单元列表。
            queue_limit: 待播队列长度上限。
        """
        self._players = players
        self._busy: list[bool] = [False] * len(players)
        self._queue_limit = queue_limit
        self._pending: deque[_PendingPlay] = deque()
        self._is_draining = False
        for index, player in enumerate(players):
            # QSoundEffect.playingChanged() 不带参数，槽函数不能声明形参，
            # 否则 PySide6 会传入 None 并反复触发 Shiboken 转换错误。
            player.playingChanged.connect(partial(self._on_playing_changed, index))

    def play(self, volume: float, *, protected: bool = False) -> None:
        """播放一次音效：有空闲单元立即发声，否则入队等待。

        Args:
            volume: 归一化音量，范围 0.0-1.0。
            protected: 队列已满时是否保留该请求（丢弃更早的普通请求）。
        """
        if self._try_start(volume):
            return
        self._enqueue(_PendingPlay(volume=volume, protected=protected))

    def _try_start(self, volume: float) -> bool:
        for index, player in enumerate(self._players):
            if not self._busy[index]:
                self._busy[index] = True
                player.setVolume(volume)
                player.play()
                return True
        return False

    def _enqueue(self, request: _PendingPlay) -> None:
        if len(self._pending) >= self._queue_limit:
            if not request.protected:
                return
            self._drop_oldest_unprotected()
        self._pending.append(request)

    def _drop_oldest_unprotected(self) -> None:
        for index, pending in enumerate(self._pending):
            if not pending.protected:
                del self._pending[index]
                return
        if self._pending:
            self._pending.popleft()

    def set_audio_device(self, device: QAudioDevice) -> None:
        """切换通道内所有发声单元使用的音频输出设备。

        Args:
            device: 目标音频输出设备。
        """
        for player in self._players:
            player.setAudioDevice(device)

    def _on_playing_changed(self, index: int) -> None:
        """发声单元播放状态变化时释放占用并继续出队。

        Args:
            index: 触发信号的发生单元下标。
        """
        # 预加载期间调用 play() 时 isPlaying() 仍为 False，因此占用状态以 _busy 为准，
        # 只在发声单元真正播放结束（或加载失败）时释放。
        if self._players[index].isPlaying():
            return
        self._busy[index] = False
        self._drain()

    def _drain(self) -> None:
        # play() 可能同步触发 playingChanged，需要防止重入导致同一请求重复出队。
        if self._is_draining:
            return
        self._is_draining = True
        try:
            while self._pending:
                request = self._pending[0]
                if not self._try_start(request.volume):
                    return
                self._pending.popleft()
        finally:
            self._is_draining = False

    def stop_all(self) -> None:
        """停止通道内所有发声单元并清空待播队列。"""
        self._pending.clear()
        for index, player in enumerate(self._players):
            self._busy[index] = False
            player.stop()


class _VoiceChannel:
    """语音播报通道：单发声单元，新语音打断旧语音。

    Note:
        语音不并发重叠：多条中文语音同时播放会互相干扰，
        因此保持「最新播报优先」的打断语义（与 ``AudioService`` 的合成任务策略一致）。
    """

    def __init__(self, audio_device: QAudioDevice | None = None) -> None:
        self._player = QSoundEffect()
        if audio_device is not None:
            self._player.setAudioDevice(audio_device)

    def set_audio_device(self, device: QAudioDevice) -> None:
        """切换语音通道使用的音频输出设备。

        Args:
            device: 目标音频输出设备。
        """
        self._player.setAudioDevice(device)

    def play(self, path: Path, volume: float) -> None:
        """播放 WAV 语音并打断当前语音。

        Args:
            path: WAV 文件路径。
            volume: 归一化音量，范围 0.0-1.0。
        """
        self._player.stop()
        self._player.setSource(QUrl.fromLocalFile(str(path.resolve())))
        self._player.setVolume(volume)
        self._player.play()

    def stop(self) -> None:
        """停止当前语音播放。"""
        self._player.stop()


class SoundPlayer:
    """统一的 ``QSoundEffect`` 音频播放管理器。

    所有播放请求（界面音效、扫码结果、语音 WAV 与停止控制）都由本类收口：
    音效按文件建立并发通道池，共用同一播放与排队机制（``ERROR`` 与 ``SCAN_ERROR``
    共用 ``mc_error.wav`` 通道）；语音走独立单通道，新语音打断旧语音。

    Attributes:
        POLYPHONY: 每个音效文件预加载的并发发声单元数量。
        QUEUE_LIMIT: 每个音效通道最多积压的待播请求条数。
    """

    POLYPHONY: int = 4
    QUEUE_LIMIT: int = 8

    def __init__(
        self,
        sound_dir: Path,
        audio_device: QAudioDevice | None = None,
    ) -> None:
        """加载音效通道并创建语音通道（必须在 GUI 线程调用）。

        Args:
            sound_dir: 音效 WAV 所在目录。
            audio_device: 初始音频输出设备，``None`` 表示使用系统默认。
        """
        self._sound_dir = sound_dir
        self._audio_device: QAudioDevice | None = audio_device
        self._channels: dict[str, _EffectChannel] = {}
        self._voice_channel: _VoiceChannel = _VoiceChannel(audio_device)
        self._available = False
        self._load_channels()

    @property
    def is_available(self) -> bool:
        """是否至少加载了一个可播放的音效通道。"""
        return self._available

    @staticmethod
    def _volume_to_float(volume: int) -> float:
        clamped = max(0, min(100, volume))
        return clamped / 100.0

    def _load_channels(self) -> None:
        for effect in SoundEffect:
            if effect.value in self._channels:
                continue
            path = self._sound_dir / effect.value
            if not path.exists():
                _logger.warning("音效文件缺失，已跳过: %s", path)
                continue
            players: list[QSoundEffect] = []
            for _ in range(self.POLYPHONY):
                player = QSoundEffect()
                if self._audio_device is not None:
                    player.setAudioDevice(self._audio_device)
                player.setSource(QUrl.fromLocalFile(str(path.resolve())))
                players.append(player)
            self._channels[effect.value] = _EffectChannel(
                players, self.QUEUE_LIMIT
            )
            self._available = True

    def set_audio_device(self, device: QAudioDevice) -> None:
        """切换所有音效与语音通道使用的音频输出设备。

        Args:
            device: 目标音频输出设备。
        """
        self._audio_device = device
        for channel in self._channels.values():
            channel.set_audio_device(device)
        self._voice_channel.set_audio_device(device)

    def play(self, effect: SoundEffect, volume: int) -> None:
        """播放一个通用音效（同一音效可并发重叠，不再截断前一次播放）。

        Args:
            effect: 音效枚举。
            volume: 音量 0-100。
        """
        if not self._available:
            return
        channel = self._channels.get(effect.value)
        if channel is None:
            return
        channel.play(self._volume_to_float(volume))

    def enqueue_scan_result(self, is_success: bool, volume: int) -> None:
        """逐件播放扫码结果音效（与通用音效共用并发通道，每件入队一次）。

        Note:
            失败音效标记为受保护请求，队列满时优先保留扫码失败反馈。

        Args:
            is_success: ``True`` 播放成功音，``False`` 播放失败音。
            volume: 音量 0-100。
        """
        if not self._available:
            return
        effect = (
            SoundEffect.SCAN_SUCCESS if is_success else SoundEffect.SCAN_ERROR
        )
        channel = self._channels.get(effect.value)
        if channel is None:
            return
        channel.play(self._volume_to_float(volume), protected=not is_success)

    def play_wav(self, path: Path, volume: int) -> None:
        """播放语音 WAV（最新语音打断当前语音）。

        Args:
            path: WAV 文件路径。
            volume: 音量 0-100。
        """
        if not self._available:
            return
        self._voice_channel.play(path, self._volume_to_float(volume))

    def stop_voice(self) -> None:
        """停止当前语音播放。"""
        self._voice_channel.stop()

    def stop_all(self) -> None:
        """停止所有音效与语音，并清空待播队列。"""
        for channel in self._channels.values():
            channel.stop_all()
        self._voice_channel.stop()
