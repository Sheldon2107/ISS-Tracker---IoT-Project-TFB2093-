from flask import Flask, render_template, jsonify
import requests
import sqlite3
import time
import threading
from datetime import datetime
import os

app = Flask(__name__)

# Database setup
DB_NAME = 'iss_data.db'

def init_db():
    """Initialize the database"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS iss_telemetry (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp INTEGER,
            datetime TEXT,
            latitude REAL,
            longitude REAL,
            altitude REAL,
            velocity REAL,
            visibility TEXT
        )
    ''')
    conn.commit()
    conn.close()
    print("Database initialized")

def fetch_iss_data():
    """Fetch ISS data from API"""
    try:
        response = requests.get('https://api.wheretheiss.at/v1/satellites/25544', timeout=10)
        if response.status_code == 200:
            return response.json()
        else:
            print(f"API request failed with status code: {response.status_code}")
            return None
    except Exception as e:
        print(f"Error fetching ISS data: {e}")
        return None

def store_iss_data(data):
    """Store ISS data in database"""
    if not data:
        return
    
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO iss_telemetry 
            (timestamp, datetime, latitude, longitude, altitude, velocity, visibility)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            data.get('timestamp'),
            datetime.fromtimestamp(data.get('timestamp')).strftime('%Y-%m-%d %H:%M:%S'),
            data.get('latitude'),
            data.get('longitude'),
            data.get('altitude'),
            data.get('velocity'),
            data.get('visibility')
        ))
        
        conn.commit()
        conn.close()
        print(f"Data stored at {datetime.now()}")
    except Exception as e:
        print(f"Error storing data: {e}")

def data_collection_loop():
    """Continuous data collection loop"""
    print("Starting data collection loop...")
    while True:
        try:
            data = fetch_iss_data()
            if data:
                store_iss_data(data)
            time.sleep(60)  # Collect every 60 seconds (respects rate limit)
        except Exception as e:
            print(f"Error in collection loop: {e}")
            time.sleep(60)

@app.route('/')
def index():
    """Render main dashboard"""
    return render_template('index.html')

@app.route('/api/current')
def get_current():
    """Get current ISS position"""
    data = fetch_iss_data()
    return jsonify(data if data else {})

@app.route('/api/history')
def get_history():
    """Get historical ISS data"""
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        
        # Get all data
        cursor.execute('''
            SELECT timestamp, datetime, latitude, longitude, altitude, velocity
            FROM iss_telemetry
            ORDER BY timestamp DESC
            LIMIT 10000
        ''')
        
        rows = cursor.fetchall()
        conn.close()
        
        history = []
        for row in rows:
            history.append({
                'timestamp': row[0],
                'datetime': row[1],
                'latitude': row[2],
                'longitude': row[3],
                'altitude': row[4],
                'velocity': row[5]
            })
        
        return jsonify(history)
    except Exception as e:
        print(f"Error fetching history: {e}")
        return jsonify([])

@app.route('/api/analytics')
def get_analytics():
    """Get analytics data"""
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        
        # Max/Min longitude
        cursor.execute('SELECT MAX(longitude), MIN(longitude) FROM iss_telemetry')
        lon_stats = cursor.fetchone()
        
        # Max/Min altitude
        cursor.execute('SELECT MAX(altitude), MIN(altitude) FROM iss_telemetry')
        alt_stats = cursor.fetchone()
        
        # Total records
        cursor.execute('SELECT COUNT(*) FROM iss_telemetry')
        total_records = cursor.fetchone()[0]
        
        # First and last timestamp
        cursor.execute('SELECT MIN(timestamp), MAX(timestamp) FROM iss_telemetry')
        time_range = cursor.fetchone()
        
        # Altitude changes (last 100 records)
        cursor.execute('''
            SELECT timestamp, altitude, datetime
            FROM iss_telemetry
            ORDER BY timestamp DESC
            LIMIT 100
        ''')
        altitude_data = cursor.fetchall()
        
        conn.close()
        
        # Calculate altitude changes
        altitude_changes = []
        for i in range(len(altitude_data) - 1):
            change = altitude_data[i][1] - altitude_data[i + 1][1]
            altitude_changes.append({
                'timestamp': altitude_data[i][0],
                'datetime': altitude_data[i][2],
                'altitude': altitude_data[i][1],
                'change': round(change, 2)
            })
        
        analytics = {
            'max_longitude': lon_stats[0],
            'min_longitude': lon_stats[1],
            'max_altitude': alt_stats[0],
            'min_altitude': alt_stats[1],
            'total_records': total_records,
            'start_time': datetime.fromtimestamp(time_range[0]).strftime('%Y-%m-%d %H:%M:%S') if time_range[0] else None,
            'end_time': datetime.fromtimestamp(time_range[1]).strftime('%Y-%m-%d %H:%M:%S') if time_range[1] else None,
            'altitude_changes': altitude_changes[:20]  # Last 20 changes
        }
        
        return jsonify(analytics)
    except Exception as e:
        print(f"Error calculating analytics: {e}")
        return jsonify({})

if __name__ == '__main__':
    # Initialize database
    init_db()
    
    # Start data collection in background thread
    collection_thread = threading.Thread(target=data_collection_loop, daemon=True)
    collection_thread.start()
    
    # Start Flask app
    port = int(os.environ.get('PORT', 10000))
    app.run(host='0.0.0.0', port=port, debug=False)
