import 'package:flutter/material.dart';

import '../../core/theme/theme.dart';

/// Shows the optional half of a new-record form. It goes away once pressed,
/// so a field with a problem is never hidden again.
class MoreDetailsButton extends StatelessWidget {
  const MoreDetailsButton({super.key, required this.onPressed});

  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) => OutlinedButton(
    style: OutlinedButton.styleFrom(
      minimumSize: const Size.fromHeight(AppLayout.buttonHeightLarge),
    ),
    onPressed: onPressed,
    child: const Text('More details'),
  );
}
