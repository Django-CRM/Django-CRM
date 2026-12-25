import 'package:flutter/material.dart';
import '../../core/theme/theme.dart';

/// Avatar sizes
enum AvatarSize {
  xs(24),
  sm(32),
  md(40),
  lg(48),
  xl(64),
  xxl(80);

  final double size;
  const AvatarSize(this.size);

  double get fontSize {
    switch (this) {
      case AvatarSize.xs:
        return 10;
      case AvatarSize.sm:
        return 12;
      case AvatarSize.md:
        return 14;
      case AvatarSize.lg:
        return 16;
      case AvatarSize.xl:
        return 20;
      case AvatarSize.xxl:
        return 24;
    }
  }
}

/// User Avatar Widget
/// Displays user avatar image or initials fallback
class UserAvatar extends StatelessWidget {
  final String? imageUrl;
  final String name;
  final AvatarSize size;
  final Color? backgroundColor;
  final VoidCallback? onTap;
  final bool showBorder;

  const UserAvatar({
    super.key,
    this.imageUrl,
    required this.name,
    this.size = AvatarSize.md,
    this.backgroundColor,
    this.onTap,
    this.showBorder = false,
  });

  String get _initials {
    final parts = name.trim().split(' ');
    if (parts.length >= 2) {
      return '${parts[0][0]}${parts[1][0]}'.toUpperCase();
    } else if (parts.isNotEmpty && parts[0].isNotEmpty) {
      return parts[0][0].toUpperCase();
    }
    return '?';
  }

  Color get _backgroundColor {
    if (backgroundColor != null) return backgroundColor!;
    return AppColors.getAvatarColor(name);
  }

  @override
  Widget build(BuildContext context) {
    final avatar = Container(
      width: size.size,
      height: size.size,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        color: _backgroundColor,
        border: showBorder ? Border.all(color: Colors.white, width: 2) : null,
        boxShadow: showBorder ? AppLayout.shadowSm : null,
      ),
      child: imageUrl != null && imageUrl!.isNotEmpty
          ? ClipOval(
              child: Image.network(
                imageUrl!,
                fit: BoxFit.cover,
                errorBuilder: (context, error, stackTrace) => _InitialsAvatar(
                  initials: _initials,
                  fontSize: size.fontSize,
                ),
              ),
            )
          : _InitialsAvatar(initials: _initials, fontSize: size.fontSize),
    );

    if (onTap != null) {
      return GestureDetector(onTap: onTap, child: avatar);
    }

    return avatar;
  }
}

class _InitialsAvatar extends StatelessWidget {
  final String initials;
  final double fontSize;

  const _InitialsAvatar({required this.initials, required this.fontSize});

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Text(
        initials,
        style: TextStyle(
          color: Colors.white,
          fontSize: fontSize,
          fontWeight: FontWeight.w600,
          letterSpacing: -0.5,
        ),
      ),
    );
  }
}
