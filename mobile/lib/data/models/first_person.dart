import '../../services/org_date.dart';

/// Adding the first person by hand on the welcome screen, then choosing when
/// to follow up. The web keeps the same rules in the same words
/// (`frontend/src/lib/v2/first-person.ts`).
class FirstPerson {
  const FirstPerson({
    this.firstName = '',
    this.lastName = '',
    this.phone = '',
    this.email = '',
  });

  final String firstName;
  final String lastName;
  final String phone;
  final String email;

  String get name => '${firstName.trim()} ${lastName.trim()}'.trim();

  /// What stops this person being saved, in words, or null. The API decides.
  String? problem({required bool asLead}) {
    final first = firstName.trim();
    final last = lastName.trim();
    if (!asLead && (first.isEmpty || last.isEmpty)) {
      return 'A contact needs a first and a last name.';
    }
    if (first.isEmpty && last.isEmpty) {
      return 'Add a name first. First or last will do.';
    }
    if (email.trim().isNotEmpty &&
        !RegExp(r'^[^\s@]+@[^\s@]+\.[^\s@]+$').hasMatch(email.trim())) {
      return 'That does not look like an email address.';
    }
    if (phone.trim().isNotEmpty &&
        !RegExp(r'^[\d\s\-()+.]{7,25}$').hasMatch(phone.trim())) {
      return 'That does not look like a phone number.';
    }
    return null;
  }

  /// Blank halves are left out: the API refuses an empty string for a name.
  Map<String, dynamic> toPayload({String? ownerId}) => {
    if (firstName.trim().isNotEmpty) 'first_name': firstName.trim(),
    if (lastName.trim().isNotEmpty) 'last_name': lastName.trim(),
    if (phone.trim().isNotEmpty) 'phone': phone.trim(),
    if (email.trim().isNotEmpty) 'email': email.trim(),
    'assigned_to': [?ownerId],
  };
}

/// The dates offered. A week is the last day the dashboard lists ahead.
List<({String label, DateTime date})> followUpChoices(DateTime today) => [
  (label: 'Tomorrow', date: addDays(today, 1)),
  (label: 'In 3 days', date: addDays(today, 3)),
  (label: 'Next week', date: addDays(today, 7)),
];

Map<String, dynamic> followUpPayload({
  required String name,
  required String personId,
  required bool isLead,
  required DateTime due,
  String? ownerId,
}) {
  final title = 'Follow up with $name';
  return {
    'title': title.length > 200 ? title.substring(0, 200) : title,
    'status': 'New',
    'priority': 'Medium',
    'due_date': due.toIso8601String().split('T').first,
    'assigned_to': [?ownerId],
    if (isLead) 'lead': personId else 'contacts': [personId],
  };
}
