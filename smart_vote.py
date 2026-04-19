import os
import cv2
import sqlite3
import random
import numpy as np
import face_recognition
from flask import Flask, render_template, request, redirect, url_for, session, Response

app = Flask(__name__)
app.secret_key = "voting_secret"
UPLOAD_FOLDER = 'static/uploads/'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER



known_face_encodings = []
known_face_aadhars = []
current_status = "Waiting for face..."
camera = None



def load_registered_faces():
    global known_face_encodings, known_face_aadhars

    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()
    cursor.execute("SELECT aadhar, image_path FROM users")
    rows = cursor.fetchall()
    conn.close()

    known_face_encodings = []
    known_face_aadhars = []

    for aadhar, img_path in rows:
        if os.path.exists(img_path):
            image = face_recognition.load_image_file(img_path)
            encs = face_recognition.face_encodings(image)
            if len(encs) > 0:
                known_face_encodings.append(encs[0])
                known_face_aadhars.append(aadhar)

load_registered_faces()



def create_database():
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS users (
                        id INTEGER PRIMARY KEY,
                        name TEXT,
                        email TEXT,
                        phone TEXT,
                        aadhar TEXT UNIQUE,
                        password TEXT,
                        image_path TEXT)''')
    conn.commit()
    conn.close()

create_database()




@app.route('/')
def home():
    return render_template('home.html')



@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        phone = request.form['phone']
        aadhar = request.form['aadhar']
        password = request.form['password']
        image = request.files['image']

        if not email.endswith("@gmail.com") or len(phone) != 10 or len(aadhar) != 12:
            return "Invalid data! Please enter valid email, phone (10 digits), and Aadhar (12 digits)."

        image_path = os.path.join(app.config['UPLOAD_FOLDER'], aadhar + ".jpg")
        image.save(image_path)

        try:
            conn = sqlite3.connect('database.db')
            cursor = conn.cursor()
            cursor.execute("INSERT INTO users (name, email, phone, aadhar, password, image_path) VALUES (?, ?, ?, ?, ?, ?)",
                           (name, email, phone, aadhar, password, image_path))
            conn.commit()
            conn.close()

            
            load_registered_faces()

            return redirect(url_for('home'))
        except sqlite3.IntegrityError:
            return "Aadhar number already registered!"
    return render_template('signup.html')



@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        aadhar = request.form['aadhar']
        password = request.form['password']

        conn = sqlite3.connect('database.db')
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE aadhar=? AND password=?", (aadhar, password))
        user = cursor.fetchone()
        conn.close()

        if user:
            otp = str(random.randint(100000, 999999))
            with open("otp.txt", "w") as f:
                f.write(otp)

            session['aadhar'] = aadhar
            return redirect(url_for('otp_verification'))
        else:
            return "Invalid credentials! Please sign up first."
    return render_template('login.html')



@app.route('/otp_verification', methods=['GET', 'POST'])
def otp_verification():
    if request.method == 'POST':
        entered_otp = request.form['otp']
        with open("otp.txt", "r") as f:
            saved_otp = f.read().strip()

        if entered_otp == saved_otp:
            return redirect(url_for('face_verification'))
        else:
            return "Invalid OTP!"
    return render_template('otp_verification.html')



@app.route('/face_verification')
def face_verification():
    return render_template('face_verification.html')



@app.route('/stop_stream')
def stop_stream():
    global camera
    if camera is not None:
        camera.release()
    return redirect(url_for('home'))



@app.route('/status')
def status():
    global current_status
    return {"status": current_status}



@app.route('/video_feed')
def video_feed():
    return Response(generate_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')




def generate_frames():
    global camera, current_status

    camera = cv2.VideoCapture(0)

    while True:
        success, frame = camera.read()
        if not success:
            break

        rgb_frame = frame[:, :, ::-1]  # BGR → RGB


        face_locations = face_recognition.face_locations(rgb_frame)

        voting_status = "Access Denied - Unregistered Voter"
        color = (0, 0, 255)

       
        face_encodings = face_recognition.face_encodings(rgb_frame, face_locations)

        for (top, right, bottom, left), face_encoding in zip(face_locations, face_encodings):

            matches = face_recognition.compare_faces(known_face_encodings, face_encoding, tolerance=0.48)
            name = "Unknown"

            if True in matches:
                matched_idx = matches.index(True)
                matched_aadhar = known_face_aadhars[matched_idx]

                name = "Registered Voter"
                voting_status = "Access Granted - Proceed"
                color = (0, 255, 0)

            cv2.rectangle(frame, (left, top), (right, bottom), color, 2)
            cv2.putText(frame, name, (left, top - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)

        current_status = voting_status

        cv2.putText(frame, voting_status, (50, 50),
                    cv2.FONT_HERSHEY_SIMPLEX, 1, color, 2)

        _, buffer = cv2.imencode('.jpg', frame)
        frame = buffer.tobytes()

        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')



if __name__ == '__main__':
    app.run()
