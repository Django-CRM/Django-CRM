import 'package:bottle_crm/data/api/schema.g.dart' as api;
import 'package:bottle_crm/widgets/email/choose_email.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('a blank email carries the address alone', () {
    expect(emailUri('a@x.com').toString(), 'mailto:a@x.com');
  });

  test('a template carries its subject and text, with CRLF line breaks', () {
    final uri = emailUri(
      'a@x.com',
      filled: const api.FilledEmail(
        {},
        subject: 'Q & A?',
        body: 'Hi\n\n50% #1',
      ),
    );
    expect(
      uri.toString(),
      'mailto:a@x.com?subject=Q%20%26%20A%3F&body=Hi%0D%0A%0D%0A50%25%20%231',
    );
  });

  test('the email log address is copied when there is one', () {
    expect(
      emailUri('a@x.com', bcc: 'me-1@in.x.com').toString(),
      'mailto:a@x.com?bcc=me-1%40in.x.com',
    );
  });

  test('an address cannot add recipients', () {
    expect(emailUri('a@x.com?cc=b@y.com').hasQuery, isFalse);
  });
}
