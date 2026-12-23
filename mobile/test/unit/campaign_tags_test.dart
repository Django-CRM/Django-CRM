import 'package:bottle_crm/data/models/contact.dart';
import 'package:bottle_crm/data/models/deal.dart';
import 'package:bottle_crm/data/models/lead.dart';
import 'package:bottle_crm/services/campaign_text.dart';
import 'package:flutter_test/flutter_test.dart';

const _tags = {'gclid': 'Cj0', 'utm_campaign': 'Spring'};

void main() {
  test('labels the tags there are, the campaign first', () {
    expect(campaignRows(_tags), [
      ('Campaign', 'Spring'),
      ('Google click ID', 'Cj0'),
    ]);
    expect(campaignRows(const {}), isEmpty);
  });

  test('leads, contacts and deals keep their tags', () {
    final json = {'id': 'x', 'campaign_tags': _tags};
    expect(Lead.fromJson(json).campaignTags, _tags);
    expect(Lead.fromJson(json).copyWith().campaignTags, _tags);
    expect(Contact.fromJson(json).campaignTags, _tags);
    expect(Contact.fromJson(json).copyWith().campaignTags, _tags);
    expect(Deal.fromJson(json).campaignTags, _tags);
    expect(Deal.fromJson(json).copyWith().campaignTags, _tags);
  });

  test('an API without them reads as none', () {
    expect(Lead.fromJson({'id': 'x'}).campaignTags, isEmpty);
    expect(Contact.fromJson({'id': 'x'}).campaignTags, isEmpty);
    expect(Deal.fromJson({'id': 'x'}).campaignTags, isEmpty);
  });
}
