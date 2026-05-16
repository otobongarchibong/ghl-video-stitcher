from fastapi import FastAPI, BackgroundTasks
from pydantic import BaseModel
import requests
import subprocess
import os
import uuid

app = FastAPI(title="GHL Video Stitcher Automation Engine")

class StitchRequest(BaseModel):
    video_url: str
    outro_url: str
    ghl_token: str
    contact_name: str

def merge_and_upload_worker(data: StitchRequest):
    session_id = uuid.uuid4().hex[:6]
    client_file = f"client_{session_id}.mp4"
    outro_file = f"outro_{session_id}.mp4"
    list_file = f"list_{session_id}.txt"
    output_file = f"joined_{session_id}.mp4"

    try:
        print(f"📥 Starting download for: {data.contact_name}")
        # Download VideoAsk Video
        with open(client_file, "wb") as f:
            f.write(requests.get(data.video_url).content)
            
        # Download Outro Video
        with open(outro_file, "wb") as f:
            f.write(requests.get(data.outro_url).content)

        # Create the index instruction map file for FFmpeg concat demuxer
        with open(list_file, "w") as f:
            f.write(f"file '{client_file}'\n")
            f.write(f"file '{outro_file}'\n")

        print("🎬 Multiplexing audio/video streams via FFmpeg demux...")
        # Stream-copy concat (-c copy) stitches instantly with zero re-encoding quality loss
        cmd = [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0",
            "-i", list_file, "-c", "copy", output_file
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        print("📤 Streaming final compiled file directly to GoHighLevel root library...")
        clean_name = "".join([c if c.isalnum() else "-" for c in data.contact_name]).lower()
        ghl_filename = f"joined-{clean_name}-{session_id}.mp4"

        url = "https://services.leadconnectorhq.com/medias/upload-file"
        headers = {
            "Authorization": f"Bearer {data.ghl_token}",
            "Version": "2023-02-21",
            "Accept": "application/json"
        }
        
        with open(output_file, "rb") as f:
            files = {"file": (ghl_filename, f, "video/mp4")}
            payload = {"hosted": "true", "name": ghl_filename}
            response = requests.post(url, headers=headers, data=payload, files=files)
            
        print(f"✅ Success! GHL API returned Status Code: {response.status_code}")

    except Exception as e:
        print(f"❌ Critical Automation Failure in Background Thread: {str(e)}")
    finally:
        # Strict garbage collection cleanup of local disk storage space
        for temp_file in [client_file, outro_file, list_file, output_file]:
            if os.path.exists(temp_file):
                os.remove(temp_file)

@app.post("/stitch")
async def process_webhook(payload: StitchRequest, background_tasks: BackgroundTasks):
    # Pass off to server runtime background thread instantly
    background_tasks.add_task(merge_and_upload_worker, payload)
    return {"status": "processing", "message": "Video stitching task successfully offloaded to background threads."}

@app.get("/")
def health_check():
    return {"status": "online", "engine": "FFmpeg Muxer"}