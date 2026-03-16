import os
from dotenv import load_dotenv

load_dotenv()
hf_token = os.getenv("HF_TOKEN")
if hf_token:
    os.environ["HF_TOKEN"] = hf_token
import cv2
from ultralytics import YOLO
from transformers import pipeline
from PIL import Image
import torch

face_model = YOLO('yolov8n-face.pt') 

emotion_pipe = pipeline("image-classification", 
                        model="dima806/facial_emotions_image_detection", 
                        device=0 if torch.cuda.is_available() else -1)

def process_classroom_video(video_path):
    cap = cv2.VideoCapture(video_path)
    session_data = [] # To store mood per timestamp

    print("--- Starting YOLOv8 Face Detection & Emotion Analysis ---")

    while cap.isOpened():
        ret, frame = cap.read()
        if not ret: break

        # Performance: Process 1 frame per second (assuming 30fps video)
        frame_id = int(cap.get(cv2.CAP_PROP_POS_FRAMES))
        if frame_id % 30 == 0:
            # Step A: Detect faces using YOLOv8
            results = face_model(frame, conf=0.4, verbose=False)
            
            face_crops = []
            for result in results:
                boxes = result.boxes.xyxy.cpu().numpy() # Get bounding boxes
                for box in boxes:
                    x1, y1, x2, y2 = map(int, box)
                    # Extract face crop
                    face_img = frame[y1:y2, x1:x2]
                    if face_img.size > 0:
                        # Convert BGR to RGB for the emotion model
                        face_rgb = cv2.cvtColor(face_img, cv2.COLOR_BGR2RGB)
                        face_crops.append(Image.fromarray(face_rgb))

            # Step B: Batch process emotions for all detected faces
            if face_crops:
                predictions = emotion_pipe(face_crops)
                
                # Logic to aggregate (Same as before)
                frame_emotions = {"happy": 0, "neutral": 0, "surprise": 0, "sad": 0, "angry": 0, "fear": 0, "disgust": 0}
                for pred in predictions:
                    top_label = pred[0]['label']
                    frame_emotions[top_label] += 1
                
                print(f"Time {frame_id//30}s: Detected {len(face_crops)} faces. Mood: {frame_emotions}")
                session_data.append({"time": frame_id//30, "counts": frame_emotions})

    cap.release()
    return session_data

# Example Call:
results = process_classroom_video("classroom.mp4")