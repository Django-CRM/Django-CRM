import 'package:flutter/material.dart';

import '../../services/marketing_consent.dart';

/// The marketing consent picker on the lead and contact forms.
class MarketingConsentField extends StatelessWidget {
  const MarketingConsentField({
    super.key,
    required this.value,
    required this.onChanged,
  });

  final String value;
  final ValueChanged<String>? onChanged;

  @override
  Widget build(BuildContext context) {
    return DropdownButtonFormField<String>(
      key: ValueKey(value),
      initialValue: value,
      isExpanded: true,
      decoration: const InputDecoration(
        labelText: 'Marketing consent',
        helperText:
            "Whether they agreed to marketing. A change saves today's date.",
        helperMaxLines: 2,
        border: OutlineInputBorder(),
      ),
      items: [
        for (final MapEntry(:key, value: label)
            in MarketingConsent.labels.entries)
          DropdownMenuItem(value: key, child: Text(label)),
      ],
      onChanged: onChanged == null ? null : (value) => onChanged!(value ?? ''),
    );
  }
}
