import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[0] / "src"))
from appointments.service import AppointmentService, FailableNotifier
import logging

# configure file logger
logger = logging.getLogger('appointment_service')
fh = logging.FileHandler('logs/log_post.txt')
formatter = logging.Formatter('%(asctime)s %(levelname)s [%(request_id)s] %(message)s')
fh.setFormatter(formatter)
logger.addHandler(fh)

notifier = FailableNotifier(fail_times=0)
svc = AppointmentService(notify=notifier)
appt = svc.create_appointment('user-sample', '2025-12-20T10:00:00Z')
svc.deliver_outbox()
print('Done, log written to logs/log_post.txt')
