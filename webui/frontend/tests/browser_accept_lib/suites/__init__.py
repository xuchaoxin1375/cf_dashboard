# -*- coding: utf-8 -*-
"""浏览器验收按业务域拆分的测试组。"""

from __future__ import annotations

from . import (
    auth,
    core,
    directory,
    email,
    export,
    link,
    probe,
    reload,
    removal,
    responsive,
    settings,
    smoke,
    zones,
)

SUITE_RUNNERS = {
    "smoke": smoke.run,
    "core": core.run,
    "email": email.run,
    "removal": removal.run,
    "responsive": responsive.run,
    "directory": directory.run,
    "settings": settings.run,
    "export": export.run,
    "probe": probe.run,
    "reload": reload.run,
    "link": link.run,
    "auth": auth.run,
    "zones": zones.run,
}
