import 'package:flutter/material.dart';

import '../../core/theme/theme.dart';

/// A [Wrap] whose buttons sit side by side.
///
/// The themed buttons are as wide as their parent (see
/// [AppLayout.buttonMinSizeInRow]), so in a plain [Wrap] each takes a line.
class ButtonWrap extends StatelessWidget {
  const ButtonWrap({
    super.key,
    this.spacing = 0,
    this.runSpacing = 0,
    this.alignment = WrapAlignment.start,
    this.crossAxisAlignment = WrapCrossAlignment.start,
    required this.children,
  });

  final double spacing;
  final double runSpacing;
  final WrapAlignment alignment;
  final WrapCrossAlignment crossAxisAlignment;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    const size = WidgetStatePropertyAll(AppLayout.buttonMinSizeInRow);
    ButtonStyle? fit(ButtonStyle? style) => style?.copyWith(minimumSize: size);
    return Theme(
      data: theme.copyWith(
        textButtonTheme: TextButtonThemeData(
          style: fit(theme.textButtonTheme.style),
        ),
        outlinedButtonTheme: OutlinedButtonThemeData(
          style: fit(theme.outlinedButtonTheme.style),
        ),
        elevatedButtonTheme: ElevatedButtonThemeData(
          style: fit(theme.elevatedButtonTheme.style),
        ),
      ),
      child: Wrap(
        spacing: spacing,
        runSpacing: runSpacing,
        alignment: alignment,
        crossAxisAlignment: crossAxisAlignment,
        children: children,
      ),
    );
  }
}
