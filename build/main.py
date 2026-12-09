"""程序入口。"""
from __future__ import annotations

import io
import os
import re
import struct
import sys

import pygame

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from engine import level as L          # noqa: E402
from engine import settings as S       # noqa: E402
from engine.audio import Audio         # noqa: E402
from engine.save import SaveData       # noqa: E402
from engine.scenes import MenuScene, Scene  # noqa: E402


def _icon_from_build_script():
    """优先读取 build.ps1 里 --icon 指令的参数，与打包图标保持一致。"""
    ps1 = os.path.join(S.ROOT, "build.ps1")
    if os.path.isfile(ps1):
        try:
            with open(ps1, "r", encoding="utf-8-sig") as fh:
                match = re.search(r'--icon\s+"?([^"\r\n]+)"?', fh.read())
            if match:
                name = match.group(1).strip().strip('"')
                path = os.path.join(S.ROOT, name)
                if os.path.isfile(path):
                    return path
        except Exception:      # noqa: BLE001
            pass
    return S.APP_ICON


def _load_window_icon():
    """加载 --icon 指定的图片作为窗口图标；找不到时返回 None。

    打包后图标文件不随包分发（由 PyInstaller 直接嵌入 exe），此时返回 None，
    让 Windows 使用 exe 自带的图标，仍与 --icon 参数保持一致。
    """
    path = _icon_from_build_script()
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "rb") as fh:
            data = fh.read()
        if len(data) >= 6 and struct.unpack_from("<H", data, 2)[0] == 1:
            # ICO：pygame 无法直接解码，提取其中最大的内嵌 PNG
            count = struct.unpack_from("<H", data, 4)[0]
            best = None
            for i in range(count):
                size, pos = struct.unpack_from("<II", data, 6 + 16 * i + 8)
                blob = data[pos:pos + size]
                if blob[:8] == b"\x89PNG\r\n\x1a\n" and \
                        (best is None or size > best[0]):
                    best = (size, blob)
            if best is not None:
                return pygame.image.load(io.BytesIO(best[1]))
        return pygame.image.load(path)
    except Exception:      # noqa: BLE001
        return None


class App:
    def __init__(self):
        pygame.init()
        S.ensure_dirs()
        pygame.display.set_caption(f"{S.APP_TITLE}  v{S.APP_VERSION}")
        try:
            icon = _load_window_icon()
            if icon is not None:
                pygame.display.set_icon(icon)
        except Exception:      # noqa: BLE001
            pass
        self.screen = pygame.display.set_mode((1120, 720), pygame.RESIZABLE)
        self.clock = pygame.time.Clock()
        self.running = True
        self.save = SaveData()
        if not self.save.load():
            import time
            self.save.data["created"] = int(time.time())
            self.save.save()
        self.scene: Scene | None = None
        self.editor_scene = None
        self.menu = None
        self.toasts: list = []
        self.audio = Audio(volume=float(self.save.data["options"].get("volume", 80)) / 100.0)
        self.goto(MenuScene(self))

    # -------------------------------------------------- 场景
    def goto(self, scene) -> None:
        if self.scene is not None and hasattr(self.scene, "exit"):
            self.scene.exit()
        self.scene = scene
        if hasattr(scene, "enter"):
            scene.enter()
        if isinstance(scene, MenuScene):
            self.menu = scene

    def toast(self, text: str, color=S.TEXT) -> None:
        self.toasts.append((text, 2.4, color))

    def run(self) -> None:
        while self.running:
            dt = self.clock.tick(60) / 1000.0
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    self.running = False
                    break
                if ev.type == pygame.VIDEORESIZE:
                    self.screen = pygame.display.set_mode((max(800, ev.w),
                                                           max(560, ev.h)),
                                                          pygame.RESIZABLE)
                    if self.scene is not None and hasattr(self.scene, "_build"):
                        self.scene._build()
                    continue
                if self.scene is not None:
                    try:
                        self.scene.handle(ev)
                    except Exception:      # noqa: BLE001
                        # 单次事件处理出错不应该让整个游戏退出
                        import traceback
                        traceback.print_exc()
                        self.toast("操作出错，已忽略", S.BAD)
            if not self.running:
                break
            if self.scene is not None:
                self.scene.update(dt)
                self.scene.draw(self.screen)
            self._draw_toasts(dt)
            pygame.display.flip()
            if pygame.event.peek(pygame.QUIT):
                self.running = False
        self.save.save()
        pygame.quit()

    def _draw_toasts(self, dt: float) -> None:
        out = []
        y = 84
        for text, life, color in self.toasts:
            life -= dt
            if life <= 0:
                continue
            img = S.font(13, True).render(text, True, color)
            tw = img.get_width() + 22
            rect = pygame.Rect(self.screen.get_width() - tw - 18, y, tw, 28)
            S.round_rect(self.screen, rect, S.PANEL2, 8)
            S.round_rect(self.screen, rect, color, 8, 1)
            self.screen.blit(img, (rect.x + 11, rect.centery - img.get_height() // 2))
            y += 34
            out.append((text, life, color))
        self.toasts = out


def bootstrap_content() -> None:
    """首次运行时确保至少有一份可玩的演出，并把旧关卡/特色玩法收进各自目录。"""
    S.ensure_dirs()
    L.migrate_flat_levels()
    L.migrate_flat_presets()
    if not L.list_levels():
        from engine.scenes import default_level_data
        L.save_level(L.Level(default_level_data()), "default.json")


def main() -> int:
    pygame.init()
    bootstrap_content()
    app = App()
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
