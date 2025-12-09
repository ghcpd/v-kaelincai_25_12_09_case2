from flask import Flask, request, jsonify
import uuid
import threading
import time
import logging

app = Flask(__name__)

# In-memory storage (for demo)
appointments = {}
slots = ["09:00", "10:00", "11:00", "14:00", "15:00"]  # Available slots

@app.route('/api/v2/appointments', methods=['POST'])
def book_appointment():
    data = request.get_json()
    request_id = data.get('request_id')
    if request_id in appointments:
        # Idempotency
        existing = appointments[request_id]
        return jsonify({
            "request_id": request_id,
            "status": existing["status"],
            "appointment_id": existing.get("appointment_id"),
            "slot": existing.get("slot")
        })

    appointments[request_id] = {"status": "in_progress"}

    # For testing, process synchronously and return final status
    if app.config.get('TESTING'):
        process_booking_sync(data)
        existing = appointments[request_id]
        return jsonify({
            "request_id": request_id,
            "status": existing["status"],
            "appointment_id": existing.get("appointment_id"),
            "slot": existing.get("slot")
        })
    else:
        # Simulate background processing
        threading.Thread(target=process_booking, args=(data,)).start()
        return jsonify({"request_id": request_id, "status": "in_progress"})

def process_booking_sync(data):
    try:
        # Simulate processing
        time.sleep(0.1)  # Short for tests

        preferred_slots = data.get('preferred_slots', [])
        selected_slot = select_optimal_slot(preferred_slots, data.get('constraints'))

        appointment_id = str(uuid.uuid4())
        appointments[data['request_id']] = {
            "status": "success",
            "appointment_id": appointment_id,
            "slot": selected_slot
        }
        logging.info(f"Appointment booked: {appointment_id} at {selected_slot}")
    except Exception as e:
        appointments[data['request_id']] = {"status": "failure", "error": str(e)}
        logging.error(f"Booking failed for {data['request_id']}: {e}")

def process_booking(data):
    try:
        # Simulate processing
        time.sleep(1)

        preferred_slots = data.get('preferred_slots', [])
        selected_slot = select_optimal_slot(preferred_slots, data.get('constraints'))

        appointment_id = str(uuid.uuid4())
        appointments[data['request_id']] = {
            "status": "success",
            "appointment_id": appointment_id,
            "slot": selected_slot
        }
        logging.info(f"Appointment booked: {appointment_id} at {selected_slot}")
    except Exception as e:
        appointments[data['request_id']] = {"status": "failure", "error": str(e)}
        logging.error(f"Booking failed for {data['request_id']}: {e}")

def select_optimal_slot(preferred, constraints):
    for slot in preferred:
        if slot in slots:
            return slot
    return slots[0]

@app.route('/api/v2/appointments/<request_id>', methods=['GET'])
def get_appointment_status(request_id):
    if request_id not in appointments:
        return jsonify({"error": "Request not found"}), 404
    appt = appointments[request_id]
    return jsonify({
        "request_id": request_id,
        "status": appt["status"],
        "appointment_id": appt.get("appointment_id"),
        "slot": appt.get("slot")
    })

if __name__ == '__main__':
    app.run(debug=True)