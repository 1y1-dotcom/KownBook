@echo off
chcp 65001
echo ==============================
echo 正在启动 KnowBook Django 后端...
echo ==============================

:: 进入 backend 目录
cd /d "%~dp0code\backend"

:: 检查 manage.py 是否存在
if not exist manage.py (
    echo ❌ 错误：当前目录下没有找到 manage.py 文件！
    echo 请确认脚本放在了 KnowBook 根目录，并且 backend 文件夹内有 Django 项目。
    pause
    exit /b 1
)

:: 启动 Django 开发服务器
echo ✅ 已进入 backend 目录，准备启动服务器...
python manage.py runserver

:: 如果启动失败，暂停查看错误信息
if %errorlevel% neq 0 (
    echo ❌ Django 服务器启动失败！
    pause
)
