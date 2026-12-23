import 'package:bottle_crm/data/models/attachment.dart';
import 'package:bottle_crm/data/models/email_message.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('EmailMessage.fromJson', () {
    test('splits addresses on commas', () {
      final email = EmailMessage.fromJson({
        'to_addresses': 'ada@x.io,bob@x.io',
        'cc_addresses': 'cy@x.io,dee@x.io',
      });

      expect(email.toAddresses, ['ada@x.io', 'bob@x.io']);
      expect(email.ccAddresses, ['cy@x.io', 'dee@x.io']);
    });

    test('splits addresses on semicolons', () {
      final email = EmailMessage.fromJson({
        'to_addresses': 'ada@x.io;bob@x.io',
        'cc_addresses': 'cy@x.io;dee@x.io',
      });

      expect(email.toAddresses, ['ada@x.io', 'bob@x.io']);
      expect(email.ccAddresses, ['cy@x.io', 'dee@x.io']);
    });

    test('drops extra spaces and blank entries', () {
      final email = EmailMessage.fromJson({
        'to_addresses': '  ada@x.io ,  bob@x.io ; ',
        'cc_addresses': ' cy@x.io ; , dee@x.io  ',
      });

      expect(email.toAddresses, ['ada@x.io', 'bob@x.io']);
      expect(email.ccAddresses, ['cy@x.io', 'dee@x.io']);
    });

    test('reads an empty address field as no addresses', () {
      final email = EmailMessage.fromJson({
        'to_addresses': '',
        'cc_addresses': '',
      });

      expect(email.toAddresses, isEmpty);
      expect(email.ccAddresses, isEmpty);
    });

    test('reads a missing address field as no addresses', () {
      final email = EmailMessage.fromJson({});

      expect(email.toAddresses, isEmpty);
      expect(email.ccAddresses, isEmpty);
    });

    test('reads a missing direction as in', () {
      final email = EmailMessage.fromJson({});

      expect(email.direction, 'in');
    });

    test('reads a valid date', () {
      final email = EmailMessage.fromJson({
        'received_at': '2026-10-01T09:00:00Z',
        'created_at': '2026-10-01T09:05:00Z',
      });

      expect(email.receivedAt, DateTime.utc(2026, 10, 1, 9));
      expect(email.createdAt, DateTime.utc(2026, 10, 1, 9, 5));
    });

    test('reads an unreadable date as null', () {
      final email = EmailMessage.fromJson({
        'received_at': 'not a date',
        'created_at': 'not a date',
      });

      expect(email.receivedAt, isNull);
      expect(email.createdAt, isNull);
    });
  });

  group('EmailMessage.isInbound', () {
    test('is true for in', () {
      final email = EmailMessage.fromJson({'direction': 'in'});

      expect(email.isInbound, isTrue);
    });

    test('is false for out', () {
      final email = EmailMessage.fromJson({'direction': 'out'});

      expect(email.isInbound, isFalse);
    });
  });

  group('Attachment.fromJson', () {
    test('reads a missing file name as Attachment', () {
      final attachment = Attachment.fromJson({});

      expect(attachment.fileName, 'Attachment');
    });

    test('keeps the file name it is given', () {
      final attachment = Attachment.fromJson({'file_name': 'quote.pdf'});

      expect(attachment.fileName, 'quote.pdf');
    });

    test('reads a valid date', () {
      final attachment = Attachment.fromJson({
        'created_at': '2026-10-01T09:00:00Z',
      });

      expect(attachment.createdAt, DateTime.utc(2026, 10, 1, 9));
    });

    test('reads an unreadable date as null', () {
      final attachment = Attachment.fromJson({'created_at': 'not a date'});

      expect(attachment.createdAt, isNull);
    });
  });

  group('Attachment.hasFile', () {
    test('is true for a path', () {
      final attachment = Attachment.fromJson({
        'file_path': 'attachments/quote.pdf',
      });

      expect(attachment.hasFile, isTrue);
    });

    test('is false for an empty string', () {
      final attachment = Attachment.fromJson({'file_path': ''});

      expect(attachment.hasFile, isFalse);
    });

    test('is false for only spaces', () {
      final attachment = Attachment.fromJson({'file_path': '   '});

      expect(attachment.hasFile, isFalse);
    });

    test('is false for nothing', () {
      final attachment = Attachment.fromJson({});

      expect(attachment.hasFile, isFalse);
    });
  });
}
