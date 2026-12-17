from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from racing.firebase_client import get_firestore_client


class Command(BaseCommand):
    help = 'Test Firebase Admin SDK & Firestore connection by writing and reading a healthcheck document.'

    def handle(self, *args, **options):
        try:
            db = get_firestore_client()
            doc_ref = db.collection('_healthcheck').document('django_connection_test')
            doc_ref.set({
                'status': 'ok',
                'project': 'Apex Neon Racing',
                'checked_at': timezone.now().isoformat(),
            })
            snapshot = doc_ref.get()
            if not snapshot.exists:
                raise CommandError('Firestore write succeeded but document could not be read back.')
            self.stdout.write(self.style.SUCCESS(f'Firebase Firestore connected! Data: {snapshot.to_dict()}'))
        except Exception as exc:
            raise CommandError(f'Firebase connection test failed: {exc}') from exc
