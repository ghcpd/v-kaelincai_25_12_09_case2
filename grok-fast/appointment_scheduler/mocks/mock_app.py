from flask import Flask, request, jsonify
import time

app = Flask(__name__)

@app.route('/api/v2/appointments', methods=['POST'])
def mock_book_appointment():
    data = request.get_json()
    request_id = data.get('request_id')
    if "immediate" in request_id:
        return jsonify({"request_id": request_id, "status": "success", "appointment_id": "mock-123", "slot": "09:00"})
    elif "pending" in request_id:
        return jsonify({"request_id": request_id, "status": "in_progress"})
    elif "delayed" in request_id:
        time.sleep(5)
        return jsonify({"request_id": request_id, "status": "success", "appointment_id": "mock-456", "slot": "10:00"})
    else:
        return jsonify({"request_id": request_id, "status": "failure"})

if __name__ == '__main__':
    app.run(debug=True)