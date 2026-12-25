import '../api/schema.g.dart' as api;

/// A person in the org, as `/api/users/` returns them.
///
/// Two ids, and they are not interchangeable. `id` is the Profile row, which
/// is what `assigned_to` and every picker filters on. `userId` is the User row,
/// which is the pk `/api/user/<id>/` and `/api/user/<id>/status/` take. Mixing
/// the two has silently disabled permission checks in this codebase before, so
/// both are kept and neither is derived from the other.
class TeamMember {
  const TeamMember({
    required this.id,
    required this.userId,
    required this.name,
    required this.email,
    required this.role,
    required this.isActive,
    this.lastLogin,
    this.activeTokenCount = 0,
  });

  /// Profile id.
  final String id;

  /// User id, the one the role and status endpoints address.
  final String userId;
  final String name;
  final String email;

  /// One of [teamRoles].
  final String role;
  final bool isActive;
  final DateTime? lastLogin;

  /// API tokens still authenticating as this person. The number worth acting
  /// on when the account is deactivated: the login is gone, the token is not.
  final int activeTokenCount;

  bool get isAdmin => role == 'ADMIN';

  /// Someone invited who has not signed in yet.
  bool get hasNeverSignedIn => lastLogin == null;

  /// Reads a `UserListRow`.
  factory TeamMember.fromJson(Map<String, dynamic> json) {
    final w = api.UserListRow.fromJson(json);
    final details = w.userDetails;
    final email = details?.email ?? '';
    final name = details?.name?.trim() ?? '';
    return TeamMember(
      id: w.id ?? '',
      userId: details?.id ?? '',
      // An invited person has no name until they sign in, so the email is the
      // only thing there is to call them.
      name: name.isNotEmpty ? name : (email.isNotEmpty ? email : 'Unnamed'),
      email: email,
      role: w.role ?? 'USER',
      isActive: w.isActive ?? true,
      lastLogin: DateTime.tryParse(details?.lastLogin ?? ''),
      activeTokenCount: w.activeTokenCount ?? 0,
    );
  }
}

/// A team, as `/api/teams/` returns it.
class OrgTeam {
  const OrgTeam({
    required this.id,
    required this.name,
    this.memberIds = const {},
  });

  final String id;
  final String name;

  /// Profile ids.
  final Set<String> memberIds;

  factory OrgTeam.fromJson(Map<String, dynamic> json) {
    final w = api.Teams.fromJson(json);
    return OrgTeam(
      id: w.id ?? '',
      name: w.name ?? '',
      memberIds: {
        for (final person in w.users ?? const <api.Profile>[]) ?person.id,
      },
    );
  }
}

/// The roles the backend accepts, in the order a picker offers them.
const List<String> teamRoles = ['USER', 'MANAGER', 'ADMIN'];

String roleLabel(String role) => switch (role) {
  'ADMIN' => 'Admin',
  'MANAGER' => 'Manager',
  _ => 'Member',
};
