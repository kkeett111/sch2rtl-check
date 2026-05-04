@echo off
chcp 65001 >nul 2>&1
title OpenCode CLI 安装工具

echo ============================================
echo       OpenCode CLI 一键安装工具 (Windows)
echo ============================================
echo.

:: 检查是否已安装 Node.js
where node >nul 2>&1
if %errorlevel% neq 0 (
    echo [错误] 未检测到 Node.js，正在为您下载安装...
    echo.
    echo 正在下载 Node.js LTS 安装包...
    powershell -Command "Invoke-WebRequest -Uri 'https://nodejs.org/dist/v20.18.0/node-v20.18.0-x64.msi' -OutFile '%TEMP%\node-installer.msi'"
    if %errorlevel% neq 0 (
        echo [错误] 下载 Node.js 失败，请手动从 https://nodejs.org 下载安装
        pause
        exit /b 1
    )
    echo 正在安装 Node.js（可能需要管理员权限）...
    msiexec /i "%TEMP%\node-installer.msi" /qn
    if %errorlevel% neq 0 (
        echo [提示] 自动安装失败，正在打开安装程序，请手动完成安装...
        start "" "%TEMP%\node-installer.msi"
        echo.
        echo 安装完成后，请关闭此窗口并重新运行本脚本。
        pause
        exit /b 1
    )
    set "PATH=%ProgramFiles%\nodejs;%PATH%"
    echo Node.js 安装完成!
    echo.
)

echo [1/3] 检测到 Node.js:
node --version
echo.

:: 安装 opencode-ai
echo [2/3] 正在通过 npm 安装 OpenCode CLI...
echo.
call npm install -g opencode-ai
if %errorlevel% neq 0 (
    echo.
    echo [错误] npm 安装失败，尝试使用 PowerShell 安装脚本...
    powershell -Command "irm https://opencode.ai/install.ps1 | iex"
    if %errorlevel% neq 0 (
        echo [错误] 安装失败，请检查网络连接后重试。
        pause
        exit /b 1
    )
)

:: 验证安装
echo.
echo [3/3] 验证安装...
where opencode >nul 2>&1
if %errorlevel% neq 0 (
    call npm prefix -g > "%TEMP%\npm_prefix.txt" 2>nul
    set /p NPM_PREFIX=<"%TEMP%\npm_prefix.txt"
    echo [提示] opencode 已安装但可能需要重新打开命令提示符才能使用。
) else (
    echo 安装成功! OpenCode 版本:
    opencode --version
)

:: 创建桌面快捷方式
echo.
echo 正在创建桌面快捷方式...
powershell -Command ^
  "$ws = New-Object -ComObject WScript.Shell; ^
   $desktop = $ws.SpecialFolders('Desktop'); ^
   $sc = $ws.CreateShortcut(\"$desktop\OpenCode CLI.lnk\"); ^
   $npmPrefix = (npm prefix -g 2>$null).Trim(); ^
   $opencodePath = Join-Path $npmPrefix 'opencode.cmd'; ^
   if (-not (Test-Path $opencodePath)) { $opencodePath = (Get-Command opencode -ErrorAction SilentlyContinue).Source }; ^
   if ($opencodePath) { ^
     $sc.TargetPath = 'cmd.exe'; ^
     $sc.Arguments = '/k opencode'; ^
     $sc.WorkingDirectory = [Environment]::GetFolderPath('UserProfile'); ^
     $sc.Description = 'OpenCode CLI - AI 编程助手'; ^
     $sc.Save(); ^
     Write-Host '[成功] 桌面快捷方式已创建: OpenCode CLI' ^
   } else { ^
     Write-Host '[提示] 未找到 opencode 路径，请重新打开命令提示符后手动输入 opencode 使用' ^
   }"

echo.
echo ============================================
echo  安装完成!
echo  使用方式:
echo    1. 双击桌面上的 "OpenCode CLI" 快捷方式
echo    2. 或在命令提示符中输入: opencode
echo ============================================
echo.
pause
