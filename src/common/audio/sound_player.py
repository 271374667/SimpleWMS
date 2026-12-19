import logging
from collections import deque
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtMultimedia import QSoundEffect

from src.common.audio.sound_effect import SoundEffect

_logger = logging.getLogger(__name__)


class SoundPlayer:
    """基于 QtMultimedia ``QSoundEffect`` 的音效与语音播放器。

    扫码结果音效（成功/失败）使用独立播放器池与先入先出队列，保证每件扫码反馈都能被听见；
    语音播报与普通音效独立通道，新语音会打断旧语音。

    Attributes:
        SCAN_POOL_SIZE: 成功/失败各自预加载的播放器数量。
        SCAN_QUEUE_LIMIT: 扫码结果音效最多积压的待播条数。
    """

    SCAN_POOL_SIZE: int = 4
    SCAN_QUEUE_LIMIT: int = 8

    def __init__(self, sound_dir: Path) -> None:
        """加载音效文件并预创建播放器（必须在 GUI 线程调用）。

        Args:
            sound_dir: 音效 WAV 所在目录。
        """
        self._sound_dir = sound_dir
        self._effect_players: dict[SoundEffect, QSoundEffect] = {}
        self._scan_success_pool: list[QSoundEffect] = []
        self._scan_error_pool: list[QSoundEffect] = []
        self._pending_scan: deque[tuple[bool, int]] = deque()
        self._voice_player = QSoundEffect()
        self._available = False
        self._load_players()

    @property
    def is_available(self) -> bool:
        """是否成功加载了至少一个可播放音效或语音资源。"""
        return self._available

    @staticmethod
    def _volume_to_float(volume: int) -> float:
        clamped = max(0, min(100, volume))
        return clamped / 100.0

    def _make_player(self, file_name: str) -> QSoundEffect | None:
        path = self._sound_dir / file_name
        if not path.exists():
            _logger.warning("音效文件缺失，已跳过: %s", path)
            return None
        player = QSoundEffect()
        player.setSource(QUrl.fromLocalFile(str(path.resolve())))
        return player

    def _load_players(self) -> None:
        loaded_any = False
        for effect in (
            SoundEffect.CLICK,
            SoundEffect.SCAN_SUCCESS,
            SoundEffect.SCAN_ERROR,
            SoundEffect.SUCCESS,
            SoundEffect.QUESTION,
            SoundEffect.SWITCH,
            SoundEffect.DROP,
            SoundEffect.CLEAR,
        ):
            player = self._make_player(effect.value)
            if player is not None:
                self._effect_players[effect] = player
                loaded_any = True
        for _ in range(self.SCAN_POOL_SIZE):
            success_player = self._make_player(SoundEffect.SCAN_SUCCESS.value)
            if success_player is not None:
                success_player.playingChanged.connect(self._on_scan_player_playing_changed)
                self._scan_success_pool.append(success_player)
                loaded_any = True
            error_player = self._make_player(SoundEffect.SCAN_ERROR.value)
            if error_player is not None:
                error_player.playingChanged.connect(self._on_scan_player_playing_changed)
                self._scan_error_pool.append(error_player)
                loaded_any = True
        self._available = loaded_any

    def play(self, effect: SoundEffect, volume: int) -> None:
        """立即播放一个通用音效（重复触发会从头重播）。

        Args:
            effect: 音效枚举。
            volume: 音量 0-100。
        """
        if not self._available:
            return
        player = self._effect_players.get(effect)
        if player is None:
            return
        player.stop()
        player.setVolume(self._volume_to_float(volume))
        player.play()

    def enqueue_scan_result(self, is_success: bool, volume: int) -> None:
        """逐件扫码结果音效：每件入队一次，不合并、不"最新覆盖"。

        Args:
            is_success: ``True`` 播放成功音，``False`` 播放失败音。
            volume: 音量 0-100。
        """
        if not self._available:
            return
        if self._play_scan_now(is_success, volume):
            return
        if len(self._pending_scan) >= self.SCAN_QUEUE_LIMIT:
            if not is_success:
                self._drop_oldest_pending_success()
            else:
                _logger.debug("扫码结果音效队列已满，丢弃新的成功音")
                return
        self._pending_scan.append((is_success, volume))

    def _play_scan_now(self, is_success: bool, volume: int) -> bool:
        pool = self._scan_success_pool if is_success else self._scan_error_pool
        for player in pool:
            if not player.isPlaying():
                player.stop()
                player.setVolume(self._volume_to_float(volume))
                player.play()
                return True
        return False

    def _drop_oldest_pending_success(self) -> None:
        for index, (is_success, _) in enumerate(self._pending_scan):
            if is_success:
                del self._pending_scan[index]
                return
        if self._pending_scan:
            self._pending_scan.popleft()

    def _on_scan_player_playing_changed(self) -> None:
        # QSoundEffect.playingChanged() 不带参数，不能给槽函数加 bool 形参，
        # 否则 PySide6 会传入 None 并反复触发 Shiboken 转换错误。
        self._drain_scan_queue()

    def _drain_scan_queue(self) -> None:
        while self._pending_scan:
            is_success, volume = self._pending_scan[0]
            if not self._play_scan_now(is_success, volume):
                return
            self._pending_scan.popleft()

    def play_wav(self, path: Path, volume: int) -> None:
        """播放语音 WAV（打断当前正在播放的语音）。

        Args:
            path: WAV 文件路径。
            volume: 音量 0-100。
        """
        if not self._available:
            return
        self._voice_player.stop()
        self._voice_player.setSource(QUrl.fromLocalFile(str(path.resolve())))
        self._voice_player.setVolume(self._volume_to_float(volume))
        self._voice_player.play()

    def stop_voice(self) -> None:
        """停止当前语音播放。"""
        self._voice_player.stop()

    def stop_all(self) -> None:
        """停止所有音效与语音，并清空待播队列。"""
        self._pending_scan.clear()
        for player in self._effect_players.values():
            player.stop()
        for player in [*self._scan_success_pool, *self._scan_error_pool]:
            player.stop()
        self._voice_player.stop()
