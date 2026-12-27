import '../api/schema.g.dart' as api;

/// A call, meeting, email, WhatsApp, SMS or enquiry logged on a record, from
/// `/api/interactions/`.
enum InteractionKind {
  call('call', 'Call', 'call'),
  meeting('meeting', 'Meeting', 'meeting'),
  email('email', 'Email', 'email'),
  whatsapp('whatsapp', 'WhatsApp', 'WhatsApp message'),
  sms('sms', 'Text', 'text message'),
  enquiry('enquiry', 'Enquiry', 'enquiry');

  const InteractionKind(this.value, this.label, this.noun);

  final String value;
  final String label;

  /// How a sentence names one: "Log this WhatsApp message to Maria?".
  final String noun;

  /// Every kind a person may log. An enquiry is written by the server only.
  static const loggable = [call, meeting, email, whatsapp, sms];

  bool get hasDirection => this != meeting;
  bool get hasSubject => this == email || this == meeting;

  static InteractionKind? parse(String? value) {
    for (final kind in values) {
      if (kind.value == value) return kind;
    }
    return null;
  }
}

enum CallOutcome {
  connected('connected', 'Connected'),
  noAnswer('no_answer', 'No answer'),
  voicemail('voicemail', 'Voicemail'),
  busy('busy', 'Busy'),
  wrongNumber('wrong_number', 'Wrong number');

  const CallOutcome(this.value, this.label);

  final String value;
  final String label;

  static CallOutcome? parse(String? value) {
    for (final outcome in values) {
      if (outcome.value == value) return outcome;
    }
    return null;
  }
}

/// The record kinds an interaction can belong to, named as the API's filter
/// and create parameters name them.
enum InteractionHome {
  lead('lead'),
  contact('contact'),
  account('account'),
  opportunity('opportunity'),
  ticket('case');

  const InteractionHome(this.param);

  final String param;
}

/// One record whose interactions are listed, or that a new one is logged on.
typedef InteractionTarget = ({InteractionHome home, String id});

class Interaction {
  const Interaction({
    required this.id,
    required this.kindValue,
    required this.inbound,
    required this.occurredAt,
    this.durationSeconds,
    this.durationEstimated = false,
    this.outcome = '',
    this.subject = '',
    this.body = '',
    this.loggedById,
    this.loggedByName,
    this.origin = '',
    this.canEdit = false,
  });

  final String id;

  /// As the server sent it, so a kind added later still shows.
  final String kindValue;
  final bool inbound;
  final DateTime occurredAt;
  final int? durationSeconds;
  final bool durationEstimated;
  final String outcome;
  final String subject;
  final String body;
  final String? loggedById;
  final String? loggedByName;
  final String origin;
  final bool canEdit;

  InteractionKind? get kind => InteractionKind.parse(kindValue);

  /// "Outgoing call", "Email received", "Enquiry via web form": the web's
  /// wording for a timeline row.
  String get title => switch (kind) {
    InteractionKind.call => inbound ? 'Incoming call' : 'Outgoing call',
    InteractionKind.meeting => 'Meeting',
    InteractionKind.email => inbound ? 'Email received' : 'Email sent',
    InteractionKind.whatsapp => inbound ? 'WhatsApp received' : 'WhatsApp sent',
    InteractionKind.sms => inbound ? 'Text received' : 'Text sent',
    InteractionKind.enquiry => switch (origin) {
      '' || 'manual' => 'Enquiry',
      'webform' => 'Enquiry via web form',
      'intake' => 'Enquiry via lead webhook',
      'email' => 'Enquiry via email',
      _ => 'Enquiry via $origin',
    },
    null => 'Activity',
  };

  /// "about 4 min" when the phone estimated it, else "4 min"; null if unknown.
  String? get durationText {
    final seconds = durationSeconds;
    if (seconds == null) return null;
    final text = shortElapsed(Duration(seconds: seconds));
    return durationEstimated ? 'about $text' : text;
  }

  /// Reads an `Interaction`.
  factory Interaction.fromJson(Map<String, dynamic> json) {
    final w = api.Interaction.fromJson(json);
    final logger = w.loggedByDetails;
    String? loggerName;
    if (logger != null) {
      final name = logger.name?.trim() ?? '';
      final email = logger.email?.trim() ?? '';
      loggerName = name.isNotEmpty
          ? name
          : (email.isNotEmpty ? email.split('@').first : null);
    }
    return Interaction(
      id: w.id ?? '',
      kindValue: w.kind ?? '',
      inbound: w.direction == 'inbound',
      occurredAt:
          DateTime.tryParse(w.occurredAt ?? '') ??
          DateTime.tryParse(w.createdAt ?? '') ??
          DateTime.fromMillisecondsSinceEpoch(0),
      durationSeconds: w.durationSeconds,
      durationEstimated: w.durationEstimated == true,
      outcome: w.outcome ?? '',
      subject: w.subject ?? '',
      body: w.body ?? '',
      loggedById: w.loggedBy,
      loggedByName: loggerName,
      origin: w.origin ?? '',
      canEdit: w.canEdit == true,
    );
  }
}

/// One record's interactions, newest first. [offered] is false when the API
/// answered 404, which an API older than interactions does.
class RecordInteractions {
  const RecordInteractions({required this.items, required this.count})
    : offered = true;

  const RecordInteractions.notOffered()
    : items = const [],
      count = 0,
      offered = false;

  final List<Interaction> items;

  /// Every interaction the record has, which can be more than [items] holds.
  final int count;
  final bool offered;
}

/// What a person logs. A meeting has no direction, and only an email or a
/// meeting has a subject, as on the web's form.
class InteractionDraft {
  const InteractionDraft({
    required this.target,
    required this.kind,
    required this.occurredAt,
    required this.origin,
    this.inbound = false,
    this.durationSeconds,
    this.durationEstimated = false,
    this.outcome,
    this.subject = '',
    this.body = '',
  });

  final InteractionTarget target;
  final InteractionKind kind;
  final DateTime occurredAt;

  /// `phone_tap` after a tap on Call, WhatsApp, SMS or Email, else `manual`.
  final String origin;
  final bool inbound;
  final int? durationSeconds;
  final bool durationEstimated;
  final CallOutcome? outcome;
  final String subject;
  final String body;

  Map<String, dynamic> toJson() => {
    'kind': kind.value,
    'direction': inbound && kind.hasDirection ? 'inbound' : 'outbound',
    'occurred_at': occurredAt.toUtc().toIso8601String(),
    if (durationSeconds != null) ...{
      'duration_seconds': durationSeconds,
      'duration_estimated': durationEstimated,
    },
    if (kind == InteractionKind.call && outcome != null)
      'outcome': outcome!.value,
    if (kind.hasSubject && subject.trim().isNotEmpty) 'subject': subject.trim(),
    if (body.trim().isNotEmpty) 'body': body.trim(),
    'origin': origin,
    target.home.param: target.id,
  };
}

/// "under a minute", "14 min", "2 h 14 min", "3 d 4 h": a call's length or a
/// lead's wait, as the web writes it.
String shortElapsed(Duration d) {
  if (d.inMinutes < 1) return 'under a minute';
  if (d.inMinutes < 60) return '${d.inMinutes} min';
  if (d.inHours < 24) {
    final minutes = d.inMinutes % 60;
    return minutes == 0 ? '${d.inHours} h' : '${d.inHours} h $minutes min';
  }
  final hours = d.inHours % 24;
  return hours == 0 ? '${d.inDays} d' : '${d.inDays} d $hours h';
}
