"""统一解析应用根目录。

源码运行时为项目目录；PyInstaller 打包后为 exe 所在目录，
避免 output/、cache/ 被写进临时解压目录（_MEIPASS）导致文件丢失。
"""
import os
import sys


def get_app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


APP_DIR = get_app_dir()
BASE = APP_DIR
