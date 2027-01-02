/// [text] as a web address to open, or null when it names anything else.
///
/// A lead's website is typed by strangers on a web form, so `tel:`, `market:`
/// and payment links are refused, as the web app's lead page does.
Uri? webUri(String text) {
  final trimmed = text.trim();
  final isWeb = RegExp(r'^https?://', caseSensitive: false).hasMatch(trimmed);
  if (!isWeb &&
      RegExp(r'^[a-z][a-z0-9+.-]*:', caseSensitive: false).hasMatch(trimmed)) {
    return null;
  }
  return Uri.tryParse(isWeb ? trimmed : 'https://$trimmed');
}
