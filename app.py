import os
import cv2
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv
from flask import Flask, render_template, request, jsonify, redirect, url_for, session, g
from werkzeug.utils import secure_filename

from ultralytics import YOLO
from transformers import pipeline
from PIL import Image
import torch

load_dotenv()

app = Flask(__name__)
app.secret_key = 'super_secret_key_for_prototype'
DB_URL = os.getenv("NEON_DATABASE_URL")

UPLOAD_FOLDER = 'uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

hf_token = os.getenv("HF_TOKEN")
if hf_token:
    os.environ["HF_TOKEN"] = hf_token
else:
    print("Warning: HF_TOKEN is not set. Model downloads may fail for private repos.")

try:
    print("Loading AI Models... This might take a moment on startup.")
    face_model = YOLO('model.pt') 
    emotion_pipe = pipeline("image-classification", 
                            model="dima806/facial_emotions_image_detection", 
                            device=0 if torch.cuda.is_available() else -1)
    AI_AVAILABLE = True
except Exception as e:
    print(f"Warning: AI Models failed to load. {e}")
    AI_AVAILABLE = False


def get_db():
    if 'db' not in g:
        g.db = psycopg2.connect(DB_URL)
    return g.db

@app.teardown_appcontext
def close_connection(exception):
    db = g.pop('db', None)
    if db is not None:
        db.close()

@app.route('/')
def index():
    return render_template('login.html')

@app.route('/login', methods=['POST'])
def login():
    user_id_input = request.form.get('userid') 
    password = request.form.get('password')
    role = request.form.get('role')

    if role == 'admin':
        if user_id_input == 'admin' and password == 'admin123':
            session['role'] = 'admin'
            session['name'] = 'System Admin'
            session['roll_number'] = 'admin'
            session['details'] = 'Full System Access'
            return redirect(url_for('admin_panel'))
        return "Invalid admin credentials.", 401

    db = get_db()
    cursor = db.cursor(cursor_factory=RealDictCursor)
    user = None
    
    if role == 'student':
        cursor.execute("SELECT * FROM students WHERE roll_number=%s AND password=%s", (user_id_input, password))
        user = cursor.fetchone()
    elif role == 'teacher':
        cursor.execute("SELECT * FROM teachers WHERE teacher_id=%s AND password=%s", (user_id_input, password))
        user = cursor.fetchone()

    if user:
        session['role'] = role
        session['name'] = user['name']
        session['email'] = user['email']
        session['phone'] = user['phone']
        session['details'] = f"Email: {user['email']} | Phone: {user['phone']}"
        
        if role == 'student':
            session['roll_number'] = user['roll_number']
            cursor.execute("DELETE FROM suggestions WHERE sender_id = %s", (user['roll_number'],))
            db.commit()
            cursor.close()
            return redirect(url_for('student_panel'))
            
        elif role == 'teacher':
            session['roll_number'] = user['teacher_id']
            cursor.execute("TRUNCATE TABLE suggestions RESTART IDENTITY")
            cursor.execute("UPDATE reactions SET count = 0")
            db.commit()
            cursor.close()
            return redirect(url_for('teacher_panel'))
    
    cursor.close()
    return "Invalid credentials. Go back and try again.", 401

@app.route('/logout')
def logout():
    role = session.get('role')
    userid = session.get('roll_number')
    
    if role in ['student', 'teacher'] and userid:
        db = get_db()
        cursor = db.cursor()
        if role == 'student':
            cursor.execute("DELETE FROM suggestions WHERE sender_id = %s", (userid,))
        elif role == 'teacher':
            cursor.execute("TRUNCATE TABLE suggestions RESTART IDENTITY")
            cursor.execute("UPDATE reactions SET count = 0")
        db.commit()
        cursor.close()
        
    session.clear()
    return redirect(url_for('index'))

@app.route('/student')
def student_panel():
    if session.get('role') != 'student': return redirect(url_for('index'))
    return render_template('student.html', user=session)

@app.route('/teacher')
def teacher_panel():
    if session.get('role') != 'teacher': return redirect(url_for('index'))
    return render_template('teacher.html', user=session)

@app.route('/admin')
def admin_panel():
    if session.get('role') != 'admin': return redirect(url_for('index'))
    return render_template('admin.html', user=session)

@app.route('/api/react', methods=['POST'])
def react():
    reaction = request.json.get('reaction')
    db = get_db()
    db.cursor().execute("UPDATE reactions SET count = count + 1 WHERE type = %s", (reaction,))
    db.commit()
    return jsonify({"status": "success"})

@app.route('/api/suggest', methods=['POST'])
def suggest():
    data = request.json
    text = data.get('suggestion')
    sender_id = data.get('userid') or session.get('roll_number', 'N/A')
    sender_name = data.get('name') or session.get('name', 'Anonymous')

    if text:
        db = get_db()
        db.cursor().execute("INSERT INTO suggestions (sender_id, sender_name, text) VALUES (%s, %s, %s)", (sender_id, sender_name, text))
        db.commit()
        
    return jsonify({"status": "success"})

@app.route('/api/data', methods=['GET'])
def get_data():
    role = session.get('role')
    if not role: return jsonify({"error": "Unauthorized"}), 401

    db = get_db()
    limit = 20 if role == 'teacher' else 10
    
    cursor = db.cursor(cursor_factory=RealDictCursor)
    cursor.execute("SELECT type, count FROM reactions")
    reactions = {row['type']: row['count'] for row in cursor.fetchall()}
    
    cursor.execute("SELECT id, text, reply FROM suggestions ORDER BY id DESC LIMIT %s", (limit,))
    suggestions_list = [dict(row) for row in cursor.fetchall()]
    suggestions_list.reverse() 
    cursor.close()
    
    return jsonify({"reactions": reactions, "suggestions": suggestions_list})

@app.route('/api/reply', methods=['POST'])
def reply():
    s_id = request.json.get('id')
    reply_text = request.json.get('reply')
    db = get_db()
    db.cursor().execute("UPDATE suggestions SET reply = %s WHERE id = %s", (reply_text, s_id))
    db.commit()
    return jsonify({"status": "success"})

@app.route('/api/teacher/clear', methods=['POST'])
def clear_board():
    if session.get('role') != 'teacher': return jsonify({"error": "Unauthorized"}), 403
    db = get_db()
    cursor = db.cursor()
    cursor.execute("TRUNCATE TABLE suggestions RESTART IDENTITY")
    cursor.execute("UPDATE reactions SET count = 0")
    db.commit()
    return jsonify({"status": "success"})


@app.route('/api/teacher/analyze_video', methods=['POST'])
def analyze_video():
    if session.get('role') != 'teacher': return jsonify({"error": "Unauthorized"}), 403
    if not AI_AVAILABLE: return jsonify({"error": "AI Models failed to load on server startup."}), 500
    
    if 'video' not in request.files:
        return jsonify({"error": "No video file provided"}), 400
        
    file = request.files['video']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400
        
    filename = secure_filename(file.filename)
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)
    
    try:
        cap = cv2.VideoCapture(filepath)
        session_data = []
        
        while cap.isOpened():
            ret, frame = cap.read()
            if not ret: break
            
            frame_id = int(cap.get(cv2.CAP_PROP_POS_FRAMES))
            if frame_id % 30 == 0:
                results = face_model(frame, conf=0.4, verbose=False)
                face_crops = []
                for result in results:
                    boxes = result.boxes.xyxy.cpu().numpy()
                    for box in boxes:
                        x1, y1, x2, y2 = map(int, box)
                        face_img = frame[y1:y2, x1:x2]
                        if face_img.size > 0:
                            face_rgb = cv2.cvtColor(face_img, cv2.COLOR_BGR2RGB)
                            face_crops.append(Image.fromarray(face_rgb))
                            
                if face_crops:
                    predictions = emotion_pipe(face_crops)
                    frame_emotions = {"happy": 0, "neutral": 0, "surprise": 0, "sad": 0, "angry": 0, "fear": 0, "disgust": 0}
                    for pred in predictions:
                        top_label = pred[0]['label']
                        if top_label in frame_emotions:
                            frame_emotions[top_label] += 1
                    
                    session_data.append({"time": frame_id//30, "counts": frame_emotions})
        cap.release()
        os.remove(filepath) 
        return jsonify({"status": "success", "data": session_data})
    except Exception as e:
        if os.path.exists(filepath): os.remove(filepath)
        return jsonify({"error": str(e)}), 500

@app.route('/api/admin/users', methods=['GET'])
def admin_get_users():
    if session.get('role') != 'admin': return jsonify({"error": "Unauthorized"}), 403
    cursor = get_db().cursor(cursor_factory=RealDictCursor)
    cursor.execute("SELECT id, roll_number as userid, name, email, phone FROM students ORDER BY id")
    students = [dict(row) for row in cursor.fetchall()]
    cursor.execute("SELECT id, teacher_id as userid, name, email, phone FROM teachers ORDER BY id")
    teachers = [dict(row) for row in cursor.fetchall()]
    return jsonify({"students": students, "teachers": teachers})

@app.route('/api/admin/add_user', methods=['POST'])
def admin_add_user():
    if session.get('role') != 'admin': return jsonify({"error": "Unauthorized"}), 403
    data = request.json
    db = get_db()
    cursor = db.cursor()
    try:
        if data.get('role') == 'student':
            cursor.execute("INSERT INTO students (roll_number, password, name, email, phone) VALUES (%s, %s, %s, %s, %s)",
                           (data.get('userid'), data.get('password'), data.get('name'), data.get('email'), data.get('phone')))
        elif data.get('role') == 'teacher':
            cursor.execute("INSERT INTO teachers (teacher_id, password, name, email, phone) VALUES (%s, %s, %s, %s, %s)",
                           (data.get('userid'), data.get('password'), data.get('name'), data.get('email'), data.get('phone')))
        db.commit()
        success = True
    except:
        db.rollback()
        success = False
    return jsonify({"status": "success" if success else "error"})

@app.route('/api/admin/delete_user', methods=['POST'])
def admin_delete_user():
    if session.get('role') != 'admin': return jsonify({"error": "Unauthorized"}), 403
    db = get_db()
    if request.json.get('role') == 'student':
        db.cursor().execute("DELETE FROM students WHERE id = %s", (request.json.get('id'),))
    else:
        db.cursor().execute("DELETE FROM teachers WHERE id = %s", (request.json.get('id'),))
    db.commit()
    return jsonify({"status": "success"})

@app.route('/api/admin/chats', methods=['GET'])
def admin_get_chats():
    if session.get('role') != 'admin': return jsonify({"error": "Unauthorized"}), 403
    cursor = get_db().cursor(cursor_factory=RealDictCursor)
    cursor.execute("SELECT id, sender_name, sender_id, text, reply, timestamp FROM suggestions ORDER BY id DESC")
    return jsonify({"chats": [dict(row) for row in cursor.fetchall()]})

@app.route('/api/admin/clear_chats', methods=['POST'])
def admin_clear_chats():
    if session.get('role') != 'admin': return jsonify({"error": "Unauthorized"}), 403
    db = get_db()
    db.cursor().execute("TRUNCATE TABLE suggestions RESTART IDENTITY")
    db.commit()
    return jsonify({"status": "success"})

if __name__ == '__main__':
    app.run(debug=True, port=5000)