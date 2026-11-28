import logging
from datetime import datetime, timezone

from pymongo.errors import PyMongoError

from apps.admin_auth.mongo import get_admin_logs_collection


logger = logging.getLogger(__name__)


def write_order_audit(*, admin_username, order_id, action, previous_status, new_status, changed_fields, client_ip):
    document = {
        'admin': admin_username,
        'action': action,
        'order_id': order_id,
        'previous_status': previous_status,
        'new_status': new_status,
        'changed_fields': sorted(set(changed_fields)),
        'timestamp': datetime.now(timezone.utc),
        'ip': client_ip,
    }
    try:
        get_admin_logs_collection().insert_one(document)
    except PyMongoError as error:
        logger.error(
            'MongoDB order audit write failed.',
            extra={
                'order_id': order_id,
                'action': action,
                'exception_type': type(error).__name__,
            },
        )
        return False
    return True
