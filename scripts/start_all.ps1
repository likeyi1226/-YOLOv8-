<#
.SYNOPSIS
启动明安实验室安全行为智能监测系统开发环境（后端 8000 / AI 8001 / 前端 5173）。

.DESCRIPTION
脚本从仓库根目录解析各服务工作目录，使用 backend\.venv\Scripts\python.exe 启动 FastAPI 后端，
使用 ai_service\.venv 或环境变量 LAB_AI_PYTHON（也可用 -AiPython 指定）启动 AI 服务，
使用 pnpm 启动 Vite 前端。若端口已被监听则跳过对应服务。

.EXAMPLE
powershell -ExecutionPolicy Bypass -File scripts\start_all.ps1
powershell -ExecutionPolicy Bypass -File scripts\start_all.ps1 -NoAi
powershell -ExecutionPolicy Bypass -File scripts\start_all.ps1 -DryRun
#>
param(
    [int]$BackendPort = 8000,
    [int]$AiPort = 8001,
    [int]$FrontendPort = 5173,
    [string]$BackendPython = "",
    [string]$AiPython = "",
    [string]$PnpmCommand = "pnpm",
    [switch]$NoAi,
    [switch]$NoFrontend,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$backendDir = Join-Path $repoRoot "backend"
$aiDir = Join-Path $repoRoot "ai_service"
$frontendDir = Join-Path $repoRoot "frontend"

function Test-PortListening {
    param([int]$Port)
    try {
        return [bool](Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)
    } catch {
        return $false
    }
}

function Write-StartupHeader {
    param([string]$Message)
    Write-Host ""
    Write-Host "==== $Message ====" -ForegroundColor Cyan
}

Write-StartupHeader "明安实验室安全行为智能监测系统 开发环境启动"
Write-Host "仓库目录：$repoRoot"

# ---------- Python 解释器解析 ----------
if (-not $BackendPython) {
    $backendVenv = Join-Path $backendDir ".venv\Scripts\python.exe"
    if (Test-Path $backendVenv) {
        $BackendPython = $backendVenv
    } else {
        $BackendPython = "python"
    }
}

if (-not $AiPython) {
    if ($env:LAB_AI_PYTHON) {
        $AiPython = $env:LAB_AI_PYTHON
    } else {
        $aiVenv = Join-Path $aiDir ".venv\Scripts\python.exe"
        $siblingYolo = Join-Path (Split-Path -Parent $repoRoot) "yolo_env\Scripts\python.exe"
        if (Test-Path $aiVenv) {
            $AiPython = $aiVenv
        } elseif (Test-Path $siblingYolo) {
            $AiPython = $siblingYolo
        }
    }
}

if (-not (Test-Path (Join-Path $backendDir ".env"))) {
    Write-Host "[提示] 未找到 backend\.env，将使用默认配置；首次运行请复制 backend\.env.example。" -ForegroundColor Yellow
}

# ---------- 后端 ----------
Write-StartupHeader "后端 API（端口 $BackendPort）"
if (Test-PortListening $BackendPort) {
    Write-Host "[已运行] 端口 $BackendPort 已监听，跳过后端启动。" -ForegroundColor Green
} else {
    $backendArgs = @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$BackendPort")
    if ($DryRun) {
        Write-Host "[DryRun] $BackendPython $($backendArgs -join ' ')  (工作目录：$backendDir)"
    } else {
        Start-Process -FilePath $BackendPython -ArgumentList $backendArgs -WorkingDirectory $backendDir | Out-Null
        Write-Host "[启动] 后端：$BackendPython $($backendArgs -join ' ')"
    }
}

# ---------- AI 服务 ----------
Write-StartupHeader "AI 检测服务（端口 $AiPort）"
if ($NoAi) {
    Write-Host "[跳过] 已指定 -NoAi。" -ForegroundColor Yellow
} elseif (Test-PortListening $AiPort) {
    Write-Host "[已运行] 端口 $AiPort 已监听，跳过 AI 服务启动。" -ForegroundColor Green
} elseif (-not $AiPython) {
    Write-Host "[跳过] 未找到 AI 环境，请设置 -AiPython 或环境变量 LAB_AI_PYTHON（例如 ai_service\.venv 或 yolo_env）。" -ForegroundColor Yellow
} else {
    $aiArgs = @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$AiPort")
    if ($DryRun) {
        Write-Host "[DryRun] $AiPython $($aiArgs -join ' ')  (工作目录：$aiDir)"
    } else {
        Start-Process -FilePath $AiPython -ArgumentList $aiArgs -WorkingDirectory $aiDir | Out-Null
        Write-Host "[启动] AI 服务：$AiPython $($aiArgs -join ' ')"
    }
}

# ---------- 前端 ----------
Write-StartupHeader "前端 Vite（端口 $FrontendPort）"
if ($NoFrontend) {
    Write-Host "[跳过] 已指定 -NoFrontend。" -ForegroundColor Yellow
} elseif (Test-PortListening $FrontendPort) {
    Write-Host "[已运行] 端口 $FrontendPort 已监听，跳过前端启动。" -ForegroundColor Green
} else {
    $pnpm = Get-Command $PnpmCommand -ErrorAction SilentlyContinue
    if (-not $pnpm) {
        Write-Host "[跳过] 未找到 pnpm 命令，请安装 Node.js/pnpm 或手动在 frontend 目录执行 pnpm dev。" -ForegroundColor Yellow
    } else {
        $frontendArgs = @("dev", "--", "--host", "127.0.0.1", "--port", "$FrontendPort")
        if ($DryRun) {
            Write-Host "[DryRun] $($pnpm.Source) $($frontendArgs -join ' ')  (工作目录：$frontendDir)"
        } else {
            Start-Process -FilePath $pnpm.Source -ArgumentList $frontendArgs -WorkingDirectory $frontendDir | Out-Null
            Write-Host "[启动] 前端：$($pnpm.Source) $($frontendArgs -join ' ')"
        }
    }
}

Write-StartupHeader "访问地址与演示账号"
Write-Host "前端：http://127.0.0.1:$FrontendPort"
Write-Host "后端文档：http://127.0.0.1:$BackendPort/docs"
if (-not $NoAi) {
    Write-Host "AI 文档：http://127.0.0.1:$AiPort/docs （实际监控还需 ai_service/models 下有权重）"
}
Write-Host "演示账号：admin/admin123、labadmin/labadmin123、student/student123、student2/student123（seed_demo 后）"
if ($DryRun) {
    Write-Host ""
    Write-Host "DryRun 模式：未启动任何进程。" -ForegroundColor Cyan
}
