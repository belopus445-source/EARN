# GUI_BUILD=7
param(
    [switch]$CloseTelegram,
    [switch]$CreateArchive,
    [string]$ArchiveRoot,
    [string]$ArchivePath,
    [switch]$UploadHttp,
    [string]$HttpUrl,
    [string]$HttpUser,
    [switch]$HttpInsecure
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

trap {
    $message = $_.Exception.ToString()
    try {
        [void][System.Windows.Forms.MessageBox]::Show(
            $message,
            'GUI startup error',
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Error
        )
    }
    catch {
        Write-Error $message
    }
    exit 1
}

[System.Windows.Forms.Application]::EnableVisualStyles()
[System.Windows.Forms.Application]::SetCompatibleTextRenderingDefault($false)

$csharpSource = @'
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;

public sealed class OllieRoundButton : Button
{
    private bool hover;

    public OllieRoundButton()
    {
        SetStyle(ControlStyles.UserPaint |
                 ControlStyles.AllPaintingInWmPaint |
                 ControlStyles.OptimizedDoubleBuffer, true);
        FlatStyle = FlatStyle.Flat;
        FlatAppearance.BorderSize = 0;
        TabStop = true;
        Cursor = Cursors.Hand;
        Resize += delegate { UpdateRoundRegion(); };
        MouseEnter += delegate { hover = true; Invalidate(); };
        MouseLeave += delegate { hover = false; Invalidate(); };
    }

    private void UpdateRoundRegion()
    {
        if (Width < 2 || Height < 2)
        {
            return;
        }

        Region previous = Region;
        using (GraphicsPath path = new GraphicsPath())
        {
            path.AddEllipse(0, 0, Width - 1, Height - 1);
            Region = new Region(path);
        }

        if (previous != null)
        {
            previous.Dispose();
        }
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
        e.Graphics.Clear(Parent == null ? BackColor : Parent.BackColor);

        using (GraphicsPath path = new GraphicsPath())
        using (SolidBrush fill = new SolidBrush(hover
            ? Color.FromArgb(255, 237, 185)
            : Color.FromArgb(245, 190, 72)))
        using (Pen outline = new Pen(Color.FromArgb(255, 249, 214), 3.0f))
        {
            path.AddEllipse(3, 3, Width - 7, Height - 7);
            e.Graphics.FillPath(fill, path);
            e.Graphics.DrawPath(outline, path);
        }

        using (StringFormat format = new StringFormat())
        using (SolidBrush textBrush = new SolidBrush(Color.FromArgb(22, 27, 45)))
        {
            format.Alignment = StringAlignment.Center;
            format.LineAlignment = StringAlignment.Center;
            RectangleF bounds = new RectangleF(12, 12, Width - 24, Height - 24);
            e.Graphics.DrawString(Text, Font, textBrush, bounds, format);
        }
    }
}
'@

$null = Add-Type -TypeDefinition $csharpSource -ReferencedAssemblies @('System.Windows.Forms.dll', 'System.Drawing.dll') -WarningAction SilentlyContinue

function Get-TelegramProcess {
    @(
        Get-Process -ErrorAction SilentlyContinue |
            Where-Object { $_.ProcessName -in @('Telegram', 'TelegramDesktop') }
    )
}

function Stop-TelegramCompletely {
    for ($attempt = 0; $attempt -lt 3; $attempt++) {
        $processes = @(Get-TelegramProcess)
        if ($processes.Count -eq 0) {
            if ($attempt -eq 0) {
                Write-Host 'Telegram is not running.'
            }
            return
        }

        foreach ($process in $processes) {
            try {
                Stop-Process -Id $process.Id -Force -ErrorAction Stop
            }
            catch {
                # The process may have exited between enumeration and Stop-Process.
                # The final check below decides whether it really remained alive.
            }
        }
        Start-Sleep -Milliseconds 400
    }

    $remaining = @(Get-TelegramProcess)
    if ($remaining.Count -gt 0) {
        $ids = ($remaining | ForEach-Object { $_.Id }) -join ', '
        throw "Telegram could not be closed completely. Remaining PIDs: $ids"
    }

    Write-Host 'Telegram was closed completely.'
}

function Get-ExcludedRoots {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Root
    )

    $source = [IO.Path]::GetFullPath($Root)
    if ($source.Length -gt 3) {
        $source = $source.TrimEnd('\')
    }

    @(
        @($env:EXCLUDE_DIR_1, $env:EXCLUDE_DIR_2, $env:EXCLUDE_DIR_3, $env:EXCLUDE_DIR_4) |
            Where-Object { -not [string]::IsNullOrWhiteSpace($_) } |
            ForEach-Object {
                $full = [IO.Path]::GetFullPath((Join-Path $source $_))
                if ($full.Length -gt 3) {
                    $full = $full.TrimEnd('\')
                }
                return $full
            }
    )
}

function Test-IsExcludedPath {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Path,
        [object[]]$ExcludedRoots
    )

    foreach ($excludedRoot in $ExcludedRoots) {
        if ($Path.Equals($excludedRoot, [StringComparison]::OrdinalIgnoreCase) -or
            $Path.StartsWith($excludedRoot + '\', [StringComparison]::OrdinalIgnoreCase)) {
            return $true
        }
    }
    return $false
}

function New-SourceArchive {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Root,
        [Parameter(Mandatory = $true)]
        [string]$Destination
    )

    if (-not (Test-Path -LiteralPath $Root -PathType Container)) {
        throw "Source directory does not exist: $Root"
    }

    $source = [IO.Path]::GetFullPath($Root)
    if ($source.Length -gt 3) {
        $source = $source.TrimEnd('\')
    }
    $excludedRoots = @(Get-ExcludedRoots -Root $source)
    if (Test-Path -LiteralPath $Destination) {
        Remove-Item -LiteralPath $Destination -Force -ErrorAction Stop
    }

    Add-Type -AssemblyName System.IO.Compression
    Add-Type -AssemblyName System.IO.Compression.FileSystem

    $archiveStream = $null
    $archive = $null
    try {
        $archiveStream = [IO.File]::Open(
            $Destination,
            [IO.FileMode]::CreateNew,
            [IO.FileAccess]::ReadWrite,
            [IO.FileShare]::None)
        $archive = [IO.Compression.ZipArchive]::new(
            $archiveStream,
            [IO.Compression.ZipArchiveMode]::Create,
            $false)

        $items = @(Get-ChildItem -LiteralPath $source -Force -Recurse -ErrorAction Stop)
        foreach ($item in $items) {
            if (Test-IsExcludedPath -Path $item.FullName -ExcludedRoots $excludedRoots) {
                continue
            }

            $relative = $item.FullName.Substring($source.Length).TrimStart('\')
            $parts = $relative -split '\\'
            if ($item.Name -eq 'upload-gui.ps1' -or $parts -contains '.git') {
                continue
            }
            $zipName = $relative -replace '\\', '/'
            if ($item.PSIsContainer) {
                if (-not $zipName.EndsWith('/')) {
                    $zipName += '/'
                }
                [void]$archive.CreateEntry($zipName)
                continue
            }

            $entry = $archive.CreateEntry($zipName, [IO.Compression.CompressionLevel]::Optimal)
            $inputStream = $null
            $outputStream = $null
            try {
                $inputStream = [IO.File]::OpenRead($item.FullName)
                $outputStream = $entry.Open()
                $inputStream.CopyTo($outputStream)
            }
            finally {
                if ($null -ne $outputStream) {
                    $outputStream.Dispose()
                }
                if ($null -ne $inputStream) {
                    $inputStream.Dispose()
                }
            }
        }
    }
    finally {
        if ($null -ne $archive) {
            $archive.Dispose()
        }
        if ($null -ne $archiveStream) {
            $archiveStream.Dispose()
        }
    }
}

function ConvertTo-CurlConfigValue {
    param([string]$Value)

    return '"' + $Value.Replace('\', '\\').Replace('"', '\"') + '"'
}

function Invoke-HttpUpload {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Archive,
        [Parameter(Mandatory = $true)]
        [string]$Url,
        [Parameter(Mandatory = $true)]
        [string]$User,
        [switch]$Insecure
    )

    if (-not (Test-Path -LiteralPath $Archive -PathType Leaf)) {
        throw "Archive does not exist: $Archive"
    }
    if ([string]::IsNullOrWhiteSpace($Url) -or
        [string]::IsNullOrWhiteSpace($User)) {
        throw 'HTTPS upload destination is incomplete.'
    }

    $curl = Get-Command curl.exe -ErrorAction Stop
    $password = $env:SERVER_PASSWORD
    if ([string]::IsNullOrWhiteSpace($password)) {
        $securePassword = Read-Host 'HTTPS upload password' -AsSecureString
        $passwordPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePassword)
        try {
            $password = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($passwordPointer)
        }
        finally {
            [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($passwordPointer)
        }
    }
    if ([string]::IsNullOrWhiteSpace($password)) {
        throw 'HTTPS upload password was not provided.'
    }

    $curlConfig = [IO.Path]::GetTempFileName()
    try {
        $configLines = @(
            ('user = ' + (ConvertTo-CurlConfigValue ($User + ':' + $password))),
            ('upload-file = ' + (ConvertTo-CurlConfigValue $Archive)),
            ('url = ' + (ConvertTo-CurlConfigValue $Url))
        )
        if ($Insecure) {
            $configLines += 'insecure'
        }
        [IO.File]::WriteAllLines($curlConfig, $configLines, [Text.UTF8Encoding]::new($false))
        $curlArguments = @(
            '--fail',
            '--show-error',
            '--progress-bar',
            '--connect-timeout', '30',
            '--speed-time', '120',
            '--speed-limit', '1',
            '--max-time', '86400',
            '--write-out', "`nHTTPS upload completed with HTTP status %{http_code}.`n",
            '--config', $curlConfig
        )
        & $curl.Source @curlArguments
        if ($LASTEXITCODE -ne 0) {
            throw "HTTPS upload failed with curl exit code $LASTEXITCODE"
        }
    }
    finally {
        if (Test-Path -LiteralPath $curlConfig) {
            Remove-Item -LiteralPath $curlConfig -Force -ErrorAction SilentlyContinue
        }
        $password = $null
    }
}

if ($CloseTelegram) {
    Stop-TelegramCompletely
    exit 0
}

if ($CreateArchive) {
    New-SourceArchive -Root $ArchiveRoot -Destination $ArchivePath
    exit 0
}

if ($UploadHttp) {
    Invoke-HttpUpload -Archive $ArchivePath -Url $HttpUrl -User $HttpUser -Insecure:$HttpInsecure
    exit 0
}

$script:colors = @{
    Background = [System.Drawing.Color]::FromArgb(12, 16, 30)
    Header     = [System.Drawing.Color]::FromArgb(22, 29, 52)
    Panel      = [System.Drawing.Color]::FromArgb(22, 28, 48)
    PanelDark  = [System.Drawing.Color]::FromArgb(10, 14, 26)
    Border     = [System.Drawing.Color]::FromArgb(55, 67, 99)
    Text       = [System.Drawing.Color]::FromArgb(235, 240, 255)
    Muted      = [System.Drawing.Color]::FromArgb(155, 168, 198)
    Accent     = [System.Drawing.Color]::FromArgb(91, 224, 182)
    Gold       = [System.Drawing.Color]::FromArgb(245, 190, 72)
    Pink       = [System.Drawing.Color]::FromArgb(255, 132, 174)
}

function New-UiLabel {
    param(
        [string]$Text,
        [int]$X,
        [int]$Y,
        [int]$Width,
        [int]$Height,
        [System.Drawing.Color]$Color,
        [float]$Size = 10,
        [System.Drawing.FontStyle]$Style = [System.Drawing.FontStyle]::Regular,
        [System.Drawing.ContentAlignment]$Alignment = [System.Drawing.ContentAlignment]::MiddleLeft
    )

    $label = New-Object System.Windows.Forms.Label
    $label.Text = $Text
    $label.Location = [System.Drawing.Point]::new($X, $Y)
    $label.Size = [System.Drawing.Size]::new($Width, $Height)
    $label.ForeColor = $Color
    $label.BackColor = [System.Drawing.Color]::Transparent
    $label.Font = [System.Drawing.Font]::new('Microsoft YaHei UI', $Size, $Style)
    $label.TextAlign = $Alignment
    $label.UseCompatibleTextRendering = $true
    $label.AutoEllipsis = $false
    return $label
}

function New-UiPanel {
    param(
        [int]$X,
        [int]$Y,
        [int]$Width,
        [int]$Height,
        [System.Drawing.Color]$BackColor,
        [System.Windows.Forms.BorderStyle]$BorderStyle = [System.Windows.Forms.BorderStyle]::None
    )

    $panel = New-Object System.Windows.Forms.Panel
    $panel.Location = [System.Drawing.Point]::new($X, $Y)
    $panel.Size = [System.Drawing.Size]::new($Width, $Height)
    $panel.BackColor = $BackColor
    $panel.BorderStyle = $BorderStyle
    return $panel
}

function Add-CardRow {
    param(
        [System.Windows.Forms.Control]$Parent,
        [string]$Caption,
        [string]$Value,
        [int]$Y,
        [System.Drawing.Color]$ValueColor = $script:colors.Text
    )

    $captionLabel = New-UiLabel -Text $Caption -X 18 -Y $Y -Width 105 -Height 27 `
        -Color $script:colors.Muted -Size 9.5
    $valueLabel = New-UiLabel -Text $Value -X 126 -Y $Y -Width ($Parent.Width - 145) -Height 27 `
        -Color $ValueColor -Size 9.5

    [void]$Parent.Controls.Add($captionLabel)
    [void]$Parent.Controls.Add($valueLabel)
    return $valueLabel
}

$form = New-Object System.Windows.Forms.Form
$form.Text = '美元雨 · 文件上传控制台'
$form.StartPosition = [System.Windows.Forms.FormStartPosition]::CenterScreen
$form.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::FixedSingle
$form.MaximizeBox = $false
$form.MinimizeBox = $true
$form.AutoScaleMode = [System.Windows.Forms.AutoScaleMode]::None
$form.ClientSize = [System.Drawing.Size]::new(980, 820)
$form.BackColor = $script:colors.Background
$form.ForeColor = $script:colors.Text
$form.Font = [System.Drawing.Font]::new('Microsoft YaHei UI', 10)

$header = New-UiPanel -X 0 -Y 0 -Width 980 -Height 96 -BackColor $script:colors.Header
[void]$form.Controls.Add($header)

$title = New-UiLabel -Text '文件上传控制台' -X 28 -Y 14 -Width 600 -Height 42 `
    -Color $script:colors.Text -Size 23 -Style ([System.Drawing.FontStyle]::Bold)
$subtitle = New-UiLabel -Text '云端同步 · 安全传输 · 每一个字节都有去处' -X 31 -Y 56 -Width 700 -Height 25 `
    -Color $script:colors.Muted -Size 10
[void]$header.Controls.Add($title)
[void]$header.Controls.Add($subtitle)

$brand = New-UiLabel -Text 'OLLIE / 6767' -X 770 -Y 28 -Width 175 -Height 34 `
    -Color $script:colors.Gold -Size 12 -Style ([System.Drawing.FontStyle]::Bold) `
    -Alignment ([System.Drawing.ContentAlignment]::MiddleRight)
[void]$header.Controls.Add($brand)

$connectionCard = New-UiPanel -X 24 -Y 120 -Width 452 -Height 218 `
    -BackColor $script:colors.Panel -BorderStyle ([System.Windows.Forms.BorderStyle]::FixedSingle)
[void]$form.Controls.Add($connectionCard)
$connectionTitle = New-UiLabel -Text '连接信息' -X 18 -Y 12 -Width 400 -Height 30 `
    -Color $script:colors.Accent -Size 13 -Style ([System.Drawing.FontStyle]::Bold)
[void]$connectionCard.Controls.Add($connectionTitle)

$sourceText = if ([string]::IsNullOrWhiteSpace($env:SOURCE_DIR)) { '未配置' } else { $env:SOURCE_DIR }
if ($sourceText.Length -gt 43) {
    $sourceText = '…' + $sourceText.Substring($sourceText.Length - 42)
}

[void](Add-CardRow -Parent $connectionCard -Caption '服务器状态' -Value '已配置 · 地址隐藏' -Y 53 -ValueColor $script:colors.Accent)
[void](Add-CardRow -Parent $connectionCard -Caption '上传状态' -Value 'ZIP · 结构保留' -Y 87 -ValueColor $script:colors.Gold)
[void](Add-CardRow -Parent $connectionCard -Caption '源文件夹' -Value $sourceText -Y 121)
[void](Add-CardRow -Parent $connectionCard -Caption '传输协议' -Value 'HTTPS · ZIP 压缩包' -Y 155 -ValueColor $script:colors.Accent)

$runtimeCard = New-UiPanel -X 504 -Y 120 -Width 452 -Height 218 `
    -BackColor $script:colors.Panel -BorderStyle ([System.Windows.Forms.BorderStyle]::FixedSingle)
[void]$form.Controls.Add($runtimeCard)
$runtimeTitle = New-UiLabel -Text '运行面板' -X 18 -Y 12 -Width 400 -Height 30 `
    -Color $script:colors.Pink -Size 13 -Style ([System.Drawing.FontStyle]::Bold)
[void]$runtimeCard.Controls.Add($runtimeTitle)

$script:statusValue = Add-CardRow -Parent $runtimeCard -Caption '运行状态' -Value '待机 · 等待圆按钮' -Y 53 -ValueColor $script:colors.Gold
[void](Add-CardRow -Parent $runtimeCard -Caption '上传模式' -Value '后台同步 + 手动计时' -Y 87)
$script:timerStateValue = Add-CardRow -Parent $runtimeCard -Caption '计时状态' -Value '尚未开始' -Y 121
[void](Add-CardRow -Parent $runtimeCard -Caption '零钱机制' -Value '每隔片刻掉落美元美分' -Y 155 -ValueColor $script:colors.Pink)

$description = New-UiLabel -Text '点击中央圆按钮开始计时。按钮下方的零钱雨会缓慢落下，关闭窗口不会影响文件上传。' `
    -X 70 -Y 350 -Width 840 -Height 38 -Color $script:colors.Muted -Size 10 `
    -Alignment ([System.Drawing.ContentAlignment]::MiddleCenter)
[void]$form.Controls.Add($description)

$script:roundButton = New-Object OllieRoundButton
$script:roundButton.Name = 'startTimerButton'
$script:roundButton.Text = "开始`n计时"
$script:roundButton.Location = [System.Drawing.Point]::new(385, 392)
$script:roundButton.Size = [System.Drawing.Size]::new(210, 210)
$script:roundButton.Font = [System.Drawing.Font]::new('Microsoft YaHei UI', 18, [System.Drawing.FontStyle]::Bold)
$script:roundButton.BackColor = $script:colors.Gold
$script:roundButton.ForeColor = [System.Drawing.Color]::FromArgb(22, 27, 45)
[void]$form.Controls.Add($script:roundButton)

$script:elapsedHint = New-UiLabel -Text '按下圆按钮后开始计时' -X 250 -Y 616 -Width 480 -Height 34 `
    -Color $script:colors.Muted -Size 11 -Alignment ([System.Drawing.ContentAlignment]::MiddleCenter)
[void]$form.Controls.Add($script:elapsedHint)

$script:elapsedValue = New-UiLabel -Text '00:00:00' -X 250 -Y 608 -Width 480 -Height 48 `
    -Color $script:colors.Accent -Size 25 -Style ([System.Drawing.FontStyle]::Bold) `
    -Alignment ([System.Drawing.ContentAlignment]::MiddleCenter)
$script:elapsedValue.Visible = $false
[void]$form.Controls.Add($script:elapsedValue)

$script:coinPanel = New-UiPanel -X 230 -Y 675 -Width 520 -Height 125 `
    -BackColor $script:colors.PanelDark -BorderStyle ([System.Windows.Forms.BorderStyle]::FixedSingle)
[void]$form.Controls.Add($script:coinPanel)

$script:particles = [System.Collections.Generic.List[object]]::new()
$script:coinValues = @('$0.01', '$0.02', '$0.05', '$0.10', '$0.25')
$script:random = [System.Random]::new()
$script:spawnAccumulator = 0
$script:started = $false
$script:stopwatch = [System.Diagnostics.Stopwatch]::new()

$script:coinPanel.Add_Paint({
    param($sender, $eventArgs)

    $graphics = $eventArgs.Graphics
    $graphics.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $graphics.Clear($sender.BackColor)

    $captionFont = [System.Drawing.Font]::new('Microsoft YaHei UI', 9, [System.Drawing.FontStyle]::Bold)
    $captionBrush = [System.Drawing.SolidBrush]::new($script:colors.Gold)
    $graphics.DrawString('零钱雨  ·  美分缓慢落下', $captionFont, $captionBrush, 16.0, 9.0)
    $captionFont.Dispose()
    $captionBrush.Dispose()

    $linePen = [System.Drawing.Pen]::new($script:colors.Border, 1.0)
    $graphics.DrawLine($linePen, 16, 32, $sender.ClientSize.Width - 16, 32)
    $linePen.Dispose()

    $coinFont = [System.Drawing.Font]::new('Consolas', 10, [System.Drawing.FontStyle]::Bold)
    foreach ($particle in $script:particles) {
        $coinBrush = [System.Drawing.SolidBrush]::new($particle.Color)
        $graphics.DrawString($particle.Value, $coinFont, $coinBrush, [single]$particle.X, [single]$particle.Y)
        $coinBrush.Dispose()
    }
    $coinFont.Dispose()
})

function New-CoinParticle {
    $width = [Math]::Max(80, $script:coinPanel.ClientSize.Width)
    $maxX = [Math]::Max(45, $width - 75)
    $x = $script:random.Next(22, $maxX)
    $value = $script:coinValues[$script:random.Next(0, $script:coinValues.Count)]
    $color = if ($script:random.Next(0, 4) -eq 0) { $script:colors.Pink } else { $script:colors.Gold }

    return [pscustomobject]@{
        X = [double]$x
        Y = [double]35
        Speed = [double](0.42 + ($script:random.NextDouble() * 0.28))
        Phase = [double]($script:random.NextDouble() * 6.28)
        Drift = [double](0.20 + ($script:random.NextDouble() * 0.25))
        Value = $value
        Color = $color
    }
}

$script:animationTimer = New-Object System.Windows.Forms.Timer
$script:animationTimer.Interval = 33
$script:animationTimer.Add_Tick({
    if (-not $script:started) {
        return
    }

    $elapsed = $script:stopwatch.Elapsed
    $hours = [int][Math]::Floor($elapsed.TotalHours)
    $script:elapsedValue.Text = '{0:00}:{1:00}:{2:00}' -f $hours, $elapsed.Minutes, $elapsed.Seconds

    $script:spawnAccumulator += $script:animationTimer.Interval
    if ($script:spawnAccumulator -ge 520 -and $script:particles.Count -lt 28) {
        [void]$script:particles.Add((New-CoinParticle))
        $script:spawnAccumulator = 0
    }

    for ($index = $script:particles.Count - 1; $index -ge 0; $index--) {
        $particle = $script:particles[$index]
        $particle.Y = [double]$particle.Y + [double]$particle.Speed
        $particle.X = [double]$particle.X + [Math]::Sin($particle.Phase + ($particle.Y / 30.0)) * $particle.Drift

        if ($particle.Y -gt ($script:coinPanel.ClientSize.Height + 12)) {
            $script:particles.RemoveAt($index)
        }
    }

    $script:coinPanel.Invalidate()
})

$script:roundButton.Add_Click({
    if (-not $script:started) {
        $script:started = $true
        $script:stopwatch.Restart()
        $script:spawnAccumulator = 0
        $script:elapsedHint.Visible = $false
        $script:elapsedValue.Visible = $true
        $script:roundButton.Text = "重新`n开始"
        $script:statusValue.Text = '运行中 · 计时与零钱雨已启动'
        $script:timerStateValue.Text = '计时进行中'
    }
    else {
        $script:stopwatch.Restart()
        $script:particles.Clear()
        $script:spawnAccumulator = 0
        $script:statusValue.Text = '已重置 · 从这一次点击重新计时'
        $script:timerStateValue.Text = '已重新开始'
    }

    $script:animationTimer.Start()
    $script:coinPanel.Invalidate()
})

$form.Add_FormClosed({
    $script:animationTimer.Stop()
    $script:stopwatch.Stop()

    $embeddedGuiPath = $env:OLLIE_GUI_FILE
    if (-not [string]::IsNullOrWhiteSpace($embeddedGuiPath) -and (Test-Path -LiteralPath $embeddedGuiPath)) {
        Remove-Item -LiteralPath $embeddedGuiPath -Force -ErrorAction SilentlyContinue
    }
})

[void][System.Windows.Forms.Application]::Run($form)
