import 'package:bottle_crm/data/models/contact.dart';
import 'package:bottle_crm/data/models/lead.dart';
import 'package:bottle_crm/data/models/web_form.dart';
import 'package:bottle_crm/services/marketing_consent.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  const json = {
    'id': 'x',
    'marketing_consent': 'given',
    'marketing_consent_at': '2026-12-23T12:00:00Z',
    'marketing_consent_source': 'Web form: Contact us',
  };

  test('says the answer, when and where', () {
    const text = 'Given\n23 Dec 2026 · Web form: Contact us';
    expect(Lead.fromJson(json).copyWith().consent?.text, text);
    expect(Contact.fromJson(json).copyWith().consent?.text, text);
    expect(const MarketingConsent().text, 'Not recorded');
    expect(const MarketingConsent(value: 'withdrawn').text, 'Withdrawn');
  });

  test('an API without it reads as null, not as no answer', () {
    expect(Lead.fromJson({'id': 'x'}).consent, isNull);
    expect(Contact.fromJson({'id': 'x'}).consent, isNull);
    expect(
      Contact.fromJson({'id': 'x', 'marketing_consent': ''}).consent?.text,
      'Not recorded',
    );
  });

  test('labels the list filter', () {
    expect(MarketingConsent.filterLabel('none'), 'Not recorded');
    expect(MarketingConsent.filterLabel('given'), 'Given');
  });

  test('a lead form keeps its wording, a ticket form sends none', () {
    final form = WebForm.fromJson({'id': 'f', 'consent_text': 'Send me news'});
    expect(form.consentText, 'Send me news');
    expect(form.copyWith(name: 'n').toJson()['consent_text'], 'Send me news');
    final ticket = WebForm.fromJson({'id': 'f', 'target': 'ticket'});
    expect(ticket.toJson().containsKey('consent_text'), isFalse);
  });
}
