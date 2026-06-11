"""共享测试 fixtures。"""

import pytest


@pytest.fixture
def temp_dir(tmp_path):
    """临时目录，用于文件相关测试。"""
    return tmp_path
