param(
  [string]$OutDir = "$PSScriptRoot\tts_audio",
  [string]$ViVoice = "Microsoft An",
  [string]$EnVoice = "Microsoft Zira Desktop"
)
# Đọc kịch bản bằng giọng máy Windows (mỗi câu một file <mã>.wav, 16 kHz mono) để THỬ công cụ chấm.
# Giọng máy KHÔNG thay được giọng thật: dùng để kiểm tra công cụ và so sánh tương đối giữa các cấu hình.
# Câu tiếng Anh đọc bằng giọng Anh; câu trộn đọc bằng giọng Việt (giống giảng viên Việt đọc thuật ngữ).
Add-Type -AssemblyName System.Speech
New-Item -ItemType Directory -Force $OutDir | Out-Null
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
$script = Get-Content "$PSScriptRoot\script.json" -Raw -Encoding utf8 | ConvertFrom-Json
$enShort = @('SH03', 'SH04', 'SH07', 'SH10')
foreach ($it in $script.items) {
  $voice = if ($it.cat -eq 'EN' -or $enShort -contains $it.id) { $EnVoice } else { $ViVoice }
  $s = New-Object System.Speech.Synthesis.SpeechSynthesizer
  $s.SelectVoice($voice)
  $s.Rate = -1
  $s.SetOutputToWaveFile((Join-Path $OutDir "$($it.id).wav"), $fmt)
  $s.Speak($it.text)
  $s.Dispose()
}
"Đã tạo $($script.items.Count) file trong $OutDir"
