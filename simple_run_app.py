#!/usr/bin/env python3
"""
Simple Medical Report Simplifier App Runner
Runs the Flask application with minimal dependencies and fallback analysis
"""

from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from flask_login import LoginManager, login_user, logout_user, login_required, current_user, UserMixin
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
import os
import json
import uuid
from pathlib import Path
import re

app = Flask(__name__, template_folder='frontend/templates', static_folder='frontend/static')
app.config['SECRET_KEY'] = 'your-secret-key-change-this-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///healthcare.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Initialize extensions
db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Please log in to access this page.'

# Create upload directory
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# User loader for Flask-Login
@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

# Database Models
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    first_name = db.Column(db.String(50), nullable=False)
    last_name = db.Column(db.String(50), nullable=False)
    date_of_birth = db.Column(db.Date)
    phone = db.Column(db.String(20))
    gender = db.Column(db.String(10))
    role = db.Column(db.String(20), default='patient')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)
    is_active = db.Column(db.Boolean, default=True)
    
    # Relationships
    medical_reports = db.relationship('MedicalReport', backref='patient', lazy=True, cascade='all, delete-orphan')

class MedicalReport(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    file_path = db.Column(db.String(500), nullable=False)
    extracted_text = db.Column(db.Text)
    analysis_results = db.Column(db.Text)  # JSON string
    health_score = db.Column(db.Integer)
    upload_date = db.Column(db.DateTime, default=datetime.utcnow)
    report_date = db.Column(db.Date)
    report_type = db.Column(db.String(50))
    status = db.Column(db.String(20), default='pending')

# Simple text extraction functions
def extract_text_from_pdf_simple(file):
    """Simple PDF text extraction using PyPDF2"""
    try:
        import PyPDF2
        from io import BytesIO
        
        file.seek(0)
        pdf_reader = PyPDF2.PdfReader(BytesIO(file.read()))
        text = ""
        
        for page in pdf_reader.pages:
            text += page.extract_text() + "\n"
        
        return text.strip()
    except Exception as e:
        return f"Error extracting PDF text: {str(e)}"

def extract_text_from_image_simple(file):
    """Simple image text extraction - placeholder for now"""
    return "Image text extraction requires additional OCR libraries. Please upload a PDF or text file instead."

# Simple medical analyzer
def simple_analyze_report(text):
    """Analyze medical report text and extract meaningful data"""
    if not text or not text.strip():
        return {
            'extracted_values': [],
            'health_score': None,
            'summary': 'No text found in the report for analysis.',
            'recommendations': ['Please ensure the report contains readable text']
        }
    
    analysis = {
        'extracted_values': [],
        'health_score': None,
        'summary': '',
        'recommendations': []
    }
    
    # Enhanced pattern matching for medical values
    patterns = {
        'hemoglobin': r'(?:hemoglobin|hgb|hb)[\s:]*([0-9]+\.?[0-9]*)\s*(?:g/dl|g\/dl|gm\/dl|g%)?',
        'glucose': r'(?:glucose|blood sugar|fasting glucose)[\s:]*([0-9]+\.?[0-9]*)\s*(?:mg/dl|mg\/dl|mmol/l)?',
        'cholesterol': r'(?:cholesterol|total cholesterol)[\s:]*([0-9]+\.?[0-9]*)\s*(?:mg/dl|mg\/dl|mmol/l)?',
        'blood_pressure_systolic': r'(?:bp|blood pressure)[\s:]*([0-9]+)\s*/\s*[0-9]+',
        'blood_pressure_diastolic': r'(?:bp|blood pressure)[\s:]*[0-9]+\s*/\s*([0-9]+)',
        'white_blood_cells': r'(?:wbc|white blood cells?)[\s:]*([0-9]+\.?[0-9]*)\s*(?:k/ul|k\/ul|x10\^3/ul)?',
        'red_blood_cells': r'(?:rbc|red blood cells?)[\s:]*([0-9]+\.?[0-9]*)\s*(?:m/ul|m\/ul|x10\^6/ul)?',
        'platelets': r'(?:platelets?|plt)[\s:]*([0-9]+\.?[0-9]*)\s*(?:k/ul|k\/ul|x10\^3/ul)?'
    }
    
    text_lower = text.lower()
    extracted_count = 0
    
    # Reference ranges for health scoring
    normal_ranges = {
        'hemoglobin': (12.0, 16.0),
        'glucose': (70, 100),
        'cholesterol': (0, 200),
        'blood_pressure_systolic': (90, 120),
        'blood_pressure_diastolic': (60, 80),
        'white_blood_cells': (4.0, 11.0),
        'red_blood_cells': (4.5, 5.9),
        'platelets': (150, 450)
    }
    
    for test_name, pattern in patterns.items():
        matches = re.findall(pattern, text_lower, re.IGNORECASE)
        if matches:
            try:
                value = float(matches[0])
                
                # Determine status based on normal ranges
                status = 'unknown'
                if test_name in normal_ranges:
                    min_val, max_val = normal_ranges[test_name]
                    if min_val <= value <= max_val:
                        status = 'normal'
                    else:
                        status = 'abnormal'
                
                analysis['extracted_values'].append({
                    'test': test_name.replace('_', ' ').title(),
                    'value': f"{value}",
                    'status': status
                })
                extracted_count += 1
            except (ValueError, IndexError):
                continue
    
    # Generate health score based on extracted values
    if extracted_count > 0:
        normal_count = sum(1 for val in analysis['extracted_values'] if val['status'] == 'normal')
        health_score = int((normal_count / extracted_count) * 100) if extracted_count > 0 else 50
        analysis['health_score'] = max(min(health_score, 100), 0)
    else:
        analysis['health_score'] = None
    
    # Generate summary
    if extracted_count > 0:
        analysis['summary'] = f"Successfully extracted {extracted_count} medical values from the report."
        
        normal_count = sum(1 for val in analysis['extracted_values'] if val['status'] == 'normal')
        abnormal_count = sum(1 for val in analysis['extracted_values'] if val['status'] == 'abnormal')
        
        if abnormal_count > 0:
            analysis['summary'] += f" {abnormal_count} values appear outside normal range."
            analysis['recommendations'].append('Consult with your healthcare provider about abnormal values')
        
        if normal_count > 0:
            analysis['recommendations'].append('Continue monitoring your health metrics')
            
        analysis['recommendations'].append('Regular medical check-ups are recommended')
    else:
        analysis['summary'] = 'No recognizable medical values found in the report text.'
        analysis['recommendations'] = [
            'Ensure the report contains clear medical test results',
            'Consider uploading a different format or clearer scan',
            'Consult with healthcare provider for proper interpretation'
        ]
    
    return analysis

# Routes
@app.route('/')
def home():
    """Home page with fallback HTML"""
    try:
        return render_template('index.html')
    except Exception as e:
        # Fallback if template rendering fails
        return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>WellWrap - Medical Report Simplifier</title>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 40px; background: #f5f5f5; }}
                .container {{ max-width: 800px; margin: 0 auto; background: white; padding: 30px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }}
                .btn {{ display: inline-block; padding: 10px 20px; background: #007bff; color: white; text-decoration: none; border-radius: 5px; margin: 5px; }}
                .btn:hover {{ background: #0056b3; }}
                .alert {{ padding: 10px; margin: 10px 0; border-radius: 5px; background: #fff3cd; border: 1px solid #ffeaa7; }}
            </style>
        </head>
        <body>
            <div class="container">
                <h1>🏥 WellWrap - Medical Report Simplifier</h1>
                <div class="alert">
                    <strong>Note:</strong> Running in simplified mode. Template error: {str(e)}
                </div>
                
                <p>Welcome to WellWrap! This AI-powered healthcare application transforms complex medical reports into easy-to-understand health insights.</p>
                
                <h3>🚀 Get Started:</h3>
                <a href="/register" class="btn">Register New Account</a>
                <a href="/login" class="btn">Login</a>
                <a href="/test" class="btn">Test API</a>
                
                <h3>✨ Features:</h3>
                <ul>
                    <li>📄 Upload PDF medical reports</li>
                    <li>🔍 Extract medical values automatically</li>
                    <li>📊 Get health scores and analysis</li>
                    <li>💡 Receive personalized recommendations</li>
                    <li>📈 Track health progress over time</li>
                </ul>
                
                <h3>🔐 Demo Account:</h3>
                <p>Username: <code>demo_patient</code><br>
                Password: <code>demo123</code></p>
            </div>
        </body>
        </html>
        """

@app.route('/test')
def test():
    """Simple test route"""
    try:
        user_count = User.query.count()
        return {"status": "ok", "message": "Flask app is working!", "users": user_count}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.route('/register', methods=['GET', 'POST'])
def register():
    """User registration with fallback HTML"""
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        first_name = request.form['first_name']
        last_name = request.form['last_name']
        
        # Check if user already exists
        if User.query.filter_by(username=username).first():
            flash('Username already exists. Please choose a different one.', 'danger')
            return redirect(url_for('register'))
        
        if User.query.filter_by(email=email).first():
            flash('Email already registered. Please use a different email.', 'danger')
            return redirect(url_for('register'))
        
        # Create new user
        password_hash = bcrypt.generate_password_hash(password).decode('utf-8')
        new_user = User(
            username=username,
            email=email,
            password_hash=password_hash,
            first_name=first_name,
            last_name=last_name,
            date_of_birth=datetime.now().date(),
            phone=request.form.get('phone', ''),
            gender=request.form.get('gender', '')
        )
        
        db.session.add(new_user)
        db.session.commit()
        
        flash('Registration successful! Please log in.', 'success')
        return redirect(url_for('login'))
    
    # Fallback registration form
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Register - WellWrap</title>
        <style>
            body { font-family: Arial, sans-serif; margin: 40px; background: #f5f5f5; }
            .container { max-width: 500px; margin: 0 auto; background: white; padding: 30px; border-radius: 10px; }
            .form-group { margin-bottom: 15px; }
            label { display: block; margin-bottom: 5px; font-weight: bold; }
            input { width: 100%; padding: 8px; border: 1px solid #ddd; border-radius: 4px; box-sizing: border-box; }
            .btn { background: #007bff; color: white; padding: 10px 20px; border: none; border-radius: 4px; cursor: pointer; width: 100%; }
            .btn:hover { background: #0056b3; }
        </style>
    </head>
    <body>
        <div class="container">
            <h2>🔐 Register for WellWrap</h2>
            <form method="POST">
                <div class="form-group">
                    <label>Username:</label>
                    <input type="text" name="username" required>
                </div>
                <div class="form-group">
                    <label>Email:</label>
                    <input type="email" name="email" required>
                </div>
                <div class="form-group">
                    <label>First Name:</label>
                    <input type="text" name="first_name" required>
                </div>
                <div class="form-group">
                    <label>Last Name:</label>
                    <input type="text" name="last_name" required>
                </div>
                <div class="form-group">
                    <label>Password:</label>
                    <input type="password" name="password" required>
                </div>
                <button type="submit" class="btn">Register</button>
            </form>
            <p><a href="/login">Already have an account? Login here</a></p>
            <p><a href="/">← Back to Home</a></p>
        </div>
    </body>
    </html>
    """

@app.route('/login', methods=['GET', 'POST'])
def login():
    """User login with fallback HTML"""
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        user = User.query.filter_by(username=username).first()
        
        if user and bcrypt.check_password_hash(user.password_hash, password):
            if user.is_active:
                login_user(user, remember=True)
                user.last_login = datetime.utcnow()
                db.session.commit()
                
                next_page = request.args.get('next')
                flash(f'Welcome back, {user.first_name}!', 'success')
                return redirect(next_page) if next_page else redirect(url_for('dashboard'))
            else:
                flash('Your account has been deactivated. Please contact support.', 'danger')
        else:
            flash('Invalid username or password.', 'danger')
    
    # Fallback login form
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Login - WellWrap</title>
        <style>
            body { font-family: Arial, sans-serif; margin: 40px; background: #f5f5f5; }
            .container { max-width: 400px; margin: 0 auto; background: white; padding: 30px; border-radius: 10px; }
            .form-group { margin-bottom: 15px; }
            label { display: block; margin-bottom: 5px; font-weight: bold; }
            input { width: 100%; padding: 8px; border: 1px solid #ddd; border-radius: 4px; box-sizing: border-box; }
            .btn { background: #007bff; color: white; padding: 10px 20px; border: none; border-radius: 4px; cursor: pointer; width: 100%; }
            .btn:hover { background: #0056b3; }
            .demo-info { background: #e7f3ff; padding: 15px; border-radius: 5px; margin-bottom: 20px; }
        </style>
    </head>
    <body>
        <div class="container">
            <h2>🔑 Login to WellWrap</h2>
            
            <div class="demo-info">
                <strong>Demo Account:</strong><br>
                Username: demo_patient<br>
                Password: demo123
            </div>
            
            <form method="POST">
                <div class="form-group">
                    <label>Username:</label>
                    <input type="text" name="username" required>
                </div>
                <div class="form-group">
                    <label>Password:</label>
                    <input type="password" name="password" required>
                </div>
                <button type="submit" class="btn">Login</button>
            </form>
            <p><a href="/register">Don't have an account? Register here</a></p>
            <p><a href="/">← Back to Home</a></p>
        </div>
    </body>
    </html>
    """

@app.route('/logout')
@login_required
def logout():
    """User logout"""
    logout_user()
    flash('You have been logged out successfully.', 'info')
    return redirect(url_for('home'))

@app.route('/dashboard')
@login_required
def dashboard():
    """Patient dashboard with fallback HTML"""
    try:
        return render_template('dashboard/index.html')
    except Exception as e:
        # Fallback dashboard
        recent_reports = MedicalReport.query.filter_by(user_id=current_user.id)\
                                          .order_by(MedicalReport.upload_date.desc()).limit(5).all()
        
        total_reports = MedicalReport.query.filter_by(user_id=current_user.id).count()
        
        return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Dashboard - WellWrap</title>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 20px; background: #f5f5f5; }}
                .container {{ max-width: 1000px; margin: 0 auto; }}
                .card {{ background: white; padding: 20px; margin: 10px 0; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
                .btn {{ display: inline-block; padding: 10px 20px; background: #007bff; color: white; text-decoration: none; border-radius: 5px; margin: 5px; }}
                .btn:hover {{ background: #0056b3; }}
                .stats {{ display: flex; gap: 20px; }}
                .stat-card {{ flex: 1; text-align: center; }}
                .stat-number {{ font-size: 2em; font-weight: bold; color: #007bff; }}
            </style>
        </head>
        <body>
            <div class="container">
                <h1>🏥 Welcome, {current_user.first_name}!</h1>
                
                <div class="card">
                    <h3>📊 Quick Stats</h3>
                    <div class="stats">
                        <div class="stat-card">
                            <div class="stat-number">{total_reports}</div>
                            <div>Total Reports</div>
                        </div>
                        <div class="stat-card">
                            <div class="stat-number">{len(recent_reports)}</div>
                            <div>Recent Reports</div>
                        </div>
                    </div>
                </div>
                
                <div class="card">
                    <h3>🚀 Quick Actions</h3>
                    <a href="/upload" class="btn">📄 Upload New Report</a>
                    <a href="/history" class="btn">📋 View History</a>
                    <a href="/profile" class="btn">👤 Edit Profile</a>
                    <a href="/logout" class="btn">🚪 Logout</a>
                </div>
                
                <div class="card">
                    <h3>📋 Recent Reports</h3>
                    {'<p>No reports uploaded yet. <a href="/upload">Upload your first report!</a></p>' if not recent_reports else ''}
                    {''.join([f'<p>📄 {report.original_filename} - {report.upload_date.strftime("%Y-%m-%d")} <a href="/report/{report.id}">View</a></p>' for report in recent_reports])}
                </div>
            </div>
        </body>
        </html>
        """

@app.route('/upload', methods=['GET', 'POST'])
@login_required
def upload_report():
    """Upload and analyze medical reports with simple processing"""
    if request.method == 'POST':
        if 'file' not in request.files:
            flash('No file selected.', 'danger')
            return redirect(request.url)
        
        file = request.files['file']
        if file.filename == '':
            flash('No file selected.', 'danger')
            return redirect(request.url)
        
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            unique_filename = f"{uuid.uuid4()}_{filename}"
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
            file.save(file_path)
            
            # Extract text based on file type
            extracted_text = ""
            file_type = determine_file_type(filename)
            
            try:
                if file_type == 'pdf':
                    with open(file_path, 'rb') as f:
                        extracted_text = extract_text_from_pdf_simple(f)
                elif file_type == 'image':
                    extracted_text = extract_text_from_image_simple(file)
                else:  # text file
                    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                        extracted_text = f.read()
                
                # Analyze the extracted text
                analysis_results = simple_analyze_report(extracted_text)
                
                # Create and save medical report record
                report = MedicalReport(
                    user_id=current_user.id,
                    filename=unique_filename,
                    original_filename=filename,
                    file_path=file_path,
                    extracted_text=extracted_text[:5000],  # Limit text length
                    analysis_results=json.dumps(analysis_results),
                    health_score=analysis_results.get('health_score', 50),
                    report_date=datetime.now().date(),
                    report_type=determine_report_type(filename),
                    status='analyzed'
                )
                
                db.session.add(report)
                db.session.commit()
                
                flash('Medical report uploaded and analyzed successfully!', 'success')
                return redirect(url_for('view_report', report_id=report.id))
                
            except Exception as e:
                flash(f'Error processing the uploaded file: {str(e)}', 'danger')
                if os.path.exists(file_path):
                    os.remove(file_path)
                return redirect(request.url)
        else:
            flash('Invalid file type. Please upload PDF, image, or text files only.', 'danger')
            return redirect(request.url)
    
    # Fallback upload form
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Upload Report - WellWrap</title>
        <style>
            body { font-family: Arial, sans-serif; margin: 40px; background: #f5f5f5; }
            .container { max-width: 600px; margin: 0 auto; background: white; padding: 30px; border-radius: 10px; }
            .form-group { margin-bottom: 20px; }
            label { display: block; margin-bottom: 5px; font-weight: bold; }
            input[type="file"] { width: 100%; padding: 10px; border: 2px dashed #ddd; border-radius: 4px; }
            .btn { background: #007bff; color: white; padding: 12px 24px; border: none; border-radius: 4px; cursor: pointer; }
            .btn:hover { background: #0056b3; }
            .info { background: #e7f3ff; padding: 15px; border-radius: 5px; margin-bottom: 20px; }
        </style>
    </head>
    <body>
        <div class="container">
            <h2>📄 Upload Medical Report</h2>
            
            <div class="info">
                <strong>Supported formats:</strong> PDF, JPG, PNG, TXT<br>
                <strong>Max file size:</strong> 16MB<br>
                <strong>What we analyze:</strong> Blood tests, cholesterol, glucose, blood pressure, and more
            </div>
            
            <form method="POST" enctype="multipart/form-data">
                <div class="form-group">
                    <label>Select your medical report:</label>
                    <input type="file" name="file" accept=".pdf,.jpg,.jpeg,.png,.txt" required>
                </div>
                <button type="submit" class="btn">📤 Upload & Analyze</button>
            </form>
            
            <p><a href="/dashboard">← Back to Dashboard</a></p>
        </div>
    </body>
    </html>
    """

@app.route('/report/<int:report_id>')
@login_required
def view_report(report_id):
    """View detailed report analysis"""
    report = MedicalReport.query.filter_by(id=report_id, user_id=current_user.id).first_or_404()
    
    try:
        analysis_results = json.loads(report.analysis_results) if report.analysis_results else {}
    except:
        analysis_results = {}
    
    # Fallback report view
    extracted_values = analysis_results.get('extracted_values', [])
    health_score = analysis_results.get('health_score', 'N/A')
    summary = analysis_results.get('summary', 'No analysis available')
    recommendations = analysis_results.get('recommendations', [])
    
    values_html = ""
    if extracted_values:
        values_html = "<h4>📊 Extracted Values:</h4><ul>"
        for value in extracted_values:
            status_color = "#28a745" if value['status'] == 'normal' else "#dc3545" if value['status'] == 'abnormal' else "#6c757d"
            values_html += f'<li><strong>{value["test"]}:</strong> {value["value"]} <span style="color: {status_color};">({value["status"]})</span></li>'
        values_html += "</ul>"
    
    recommendations_html = ""
    if recommendations:
        recommendations_html = "<h4>💡 Recommendations:</h4><ul>"
        for rec in recommendations:
            recommendations_html += f"<li>{rec}</li>"
        recommendations_html += "</ul>"
    
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Report Analysis - WellWrap</title>
        <style>
            body {{ font-family: Arial, sans-serif; margin: 20px; background: #f5f5f5; }}
            .container {{ max-width: 800px; margin: 0 auto; }}
            .card {{ background: white; padding: 20px; margin: 10px 0; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
            .health-score {{ font-size: 2em; font-weight: bold; text-align: center; padding: 20px; }}
            .score-excellent {{ color: #28a745; }}
            .score-good {{ color: #ffc107; }}
            .score-poor {{ color: #dc3545; }}
            .btn {{ display: inline-block; padding: 10px 20px; background: #007bff; color: white; text-decoration: none; border-radius: 5px; margin: 5px; }}
        </style>
    </head>
    <body>
        <div class="container">
            <h1>📋 Report Analysis</h1>
            
            <div class="card">
                <h3>📄 {report.original_filename}</h3>
                <p><strong>Upload Date:</strong> {report.upload_date.strftime('%Y-%m-%d %H:%M')}</p>
                <p><strong>Report Type:</strong> {report.report_type}</p>
                <p><strong>Status:</strong> {report.status.title()}</p>
            </div>
            
            <div class="card">
                <h3>🎯 Health Score</h3>
                <div class="health-score {'score-excellent' if isinstance(health_score, int) and health_score >= 80 else 'score-good' if isinstance(health_score, int) and health_score >= 60 else 'score-poor'}">
                    {health_score}{'%' if isinstance(health_score, int) else ''}
                </div>
            </div>
            
            <div class="card">
                <h3>📝 Analysis Summary</h3>
                <p>{summary}</p>
                {values_html}
                {recommendations_html}
            </div>
            
            <div class="card">
                <a href="/dashboard" class="btn">← Back to Dashboard</a>
                <a href="/history" class="btn">📋 View All Reports</a>
                <a href="/upload" class="btn">📤 Upload Another Report</a>
            </div>
        </div>
    </body>
    </html>
    """

@app.route('/history')
@login_required
def patient_history():
    """View patient history"""
    reports = MedicalReport.query.filter_by(user_id=current_user.id)\
                                 .order_by(MedicalReport.upload_date.desc()).all()
    
    reports_html = ""
    if reports:
        for report in reports:
            reports_html += f"""
            <div class="card">
                <h4>📄 {report.original_filename}</h4>
                <p><strong>Date:</strong> {report.upload_date.strftime('%Y-%m-%d')}</p>
                <p><strong>Type:</strong> {report.report_type}</p>
                <p><strong>Health Score:</strong> {report.health_score or 'N/A'}</p>
                <a href="/report/{report.id}" class="btn">View Details</a>
            </div>
            """
    else:
        reports_html = "<p>No reports uploaded yet. <a href='/upload'>Upload your first report!</a></p>"
    
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Medical History - WellWrap</title>
        <style>
            body {{ font-family: Arial, sans-serif; margin: 20px; background: #f5f5f5; }}
            .container {{ max-width: 800px; margin: 0 auto; }}
            .card {{ background: white; padding: 20px; margin: 10px 0; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
            .btn {{ display: inline-block; padding: 8px 16px; background: #007bff; color: white; text-decoration: none; border-radius: 4px; margin: 5px; }}
        </style>
    </head>
    <body>
        <div class="container">
            <h1>📋 Medical History</h1>
            {reports_html}
            <div class="card">
                <a href="/dashboard" class="btn">← Back to Dashboard</a>
                <a href="/upload" class="btn">📤 Upload New Report</a>
            </div>
        </div>
    </body>
    </html>
    """

@app.route('/profile')
@login_required
def profile():
    """User profile management - placeholder"""
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Profile - WellWrap</title>
        <style>
            body {{ font-family: Arial, sans-serif; margin: 40px; background: #f5f5f5; }}
            .container {{ max-width: 600px; margin: 0 auto; background: white; padding: 30px; border-radius: 10px; }}
            .btn {{ display: inline-block; padding: 10px 20px; background: #007bff; color: white; text-decoration: none; border-radius: 5px; margin: 5px; }}
        </style>
    </head>
    <body>
        <div class="container">
            <h2>👤 User Profile</h2>
            <p><strong>Name:</strong> {current_user.first_name} {current_user.last_name}</p>
            <p><strong>Username:</strong> {current_user.username}</p>
            <p><strong>Email:</strong> {current_user.email}</p>
            <p><strong>Member since:</strong> {current_user.created_at.strftime('%Y-%m-%d')}</p>
            
            <p><em>Profile editing will be available in the full version.</em></p>
            
            <a href="/dashboard" class="btn">← Back to Dashboard</a>
        </div>
    </body>
    </html>
    """

def allowed_file(filename):
    """Check if file type is allowed"""
    ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg', 'txt', 'doc', 'docx'}
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def determine_file_type(filename):
    """Determine the type of uploaded file"""
    extension = filename.rsplit('.', 1)[1].lower()
    if extension == 'pdf':
        return 'pdf'
    elif extension in ['png', 'jpg', 'jpeg']:
        return 'image'
    else:
        return 'text'

def determine_report_type(filename):
    """Determine report type from filename"""
    filename_lower = filename.lower()
    if any(word in filename_lower for word in ['cbc', 'blood', 'hematology', 'hemoglobin']):
        return 'Blood Test'
    elif any(word in filename_lower for word in ['lipid', 'cholesterol']):
        return 'Lipid Panel'
    elif any(word in filename_lower for word in ['metabolic', 'chemistry', 'glucose']):
        return 'Metabolic Panel'
    elif any(word in filename_lower for word in ['thyroid', 'tsh']):
        return 'Thyroid Function'
    elif any(word in filename_lower for word in ['liver', 'alt', 'ast']):
        return 'Liver Function'
    elif any(word in filename_lower for word in ['kidney', 'creatinine']):
        return 'Kidney Function'
    else:
        return 'General Medical Report'

# Initialize database
def init_db():
    """Initialize database tables"""
    with app.app_context():
        db.create_all()
        
        # Create demo user if not exists
        demo_user = User.query.filter_by(username='demo_patient').first()
        if not demo_user:
            demo_user = User(
                username='demo_patient',
                email='demo@healthcare.com',
                password_hash=bcrypt.generate_password_hash('demo123').decode('utf-8'),
                first_name='Demo',
                last_name='Patient',
                date_of_birth=datetime.now().date()
            )
            db.session.add(demo_user)
            db.session.commit()
            print("Demo user created: demo_patient/demo123")

if __name__ == '__main__':
    print("🏥 Starting WellWrap (Simple Version)...")
    print("📂 Initializing database...")
    init_db()
    
    # Check database status
    try:
        with app.app_context():
            user_count = User.query.count()
            print(f"✅ Database operational: {os.path.abspath('healthcare.db')}")
            print(f"👥 Users in database: {user_count}")
    except Exception as e:
        print(f"⚠️ Database error: {e}")
    
    print("📚 Web Application: http://localhost:5002")
    print("👤 Demo Login: demo_patient / demo123")
    print("📋 Upload medical reports and get basic analysis!")
    print("Press Ctrl+C to stop")
    app.run(debug=True, host='0.0.0.0', port=5002, use_reloader=False)