import asyncio
import io
import subprocess
import websockets
import json
from pydub import AudioSegment

WS_URL = "ws://localhost:8000/api/v1/ws/live-translate"
YOUTUBE_URL = "https://youtu.be/7bcvr3P-Eew?si=zBSJ73ujZqXM3pXW"  # Thay bằng URL video bạn muốn test
CHUNK_DURATION_SEC = 4.0  # Gửi mỗi đoạn 2 giây

async def stream_youtube_to_ws():
    print(" Đang tải luồng âm thanh từ YouTube...")

    # Dùng yt-dlp trích xuất audio stream (16000Hz, mono, 16-bit PCM wav)
    cmd = [
        "yt-dlp",
        "-f", "ba",
        "-o", "-",
        "-q",
        YOUTUBE_URL
    ]

    process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    raw_audio, _ = process.communicate()

    # Đọc toàn bộ audio vào pydub
    audio = AudioSegment.from_file(io.BytesIO(raw_audio)).set_frame_rate(16000).set_channels(1)
    chunk_ms = int(CHUNK_DURATION_SEC * 1000)
    total_duration_ms = len(audio)

    print(f" Kết nối WebSocket: {WS_URL}")
    async with websockets.connect(WS_URL) as ws:
        # Task nhận kết quả từ backend
        async def receive_messages():
            try:
                while True:
                    msg = await ws.recv()
                    data = json.loads(msg)
                    print("\n" + "="*50)
                    print(f"⏱️ Thời gian xử lý: {data.get('duration_sec')}s | Lúc: {data.get('timestamp')}")
                    print(f" Gốc ({data.get('source_lang')}): {data.get('original_text')}")
                    print(f" Dịch ({data.get('target_lang')}): {data.get('translated_text')}")
                    print("="*50)
            except websockets.exceptions.ConnectionClosed:
                pass

        receiver_task = asyncio.create_task(receive_messages())

        # Gửi từng chunk âm thanh sang WebSocket
        print(" Bắt đầu stream dữ liệu sang Backend...")
        for start_ms in range(0, total_duration_ms, chunk_ms):
            chunk = audio[start_ms : start_ms + chunk_ms]

            # Xuất chunk ra dạng raw bytes (WAV)
            buffer = io.BytesIO()
            chunk.export(buffer, format="wav")
            chunk_bytes = buffer.getvalue()

            await ws.send(chunk_bytes)
            await asyncio.sleep(CHUNK_DURATION_SEC)  # Giả lập thời gian thực

        await asyncio.sleep(3)
        receiver_task.cancel()

if __name__ == "__main__":
    asyncio.run(stream_youtube_to_ws())