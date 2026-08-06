import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:food_deals/constants.dart';
import 'package:food_deals/screens/login_screen.dart';
import 'package:food_deals/screens/signup_screen.dart';
import 'package:food_deals/services/api_service.dart';
import 'package:food_deals/theme/tokens.dart';
import 'package:food_deals/widgets/controls.dart';
import 'package:food_deals/widgets/responsive.dart';
import 'package:food_deals/widgets/states.dart';
import 'package:url_launcher/url_launcher.dart';

const _inviteLink = 'https://foodeals.app/invite';

class _FoodPrefOption {
  const _FoodPrefOption(this.id, this.label, this.emoji);

  final String id;
  final String label;
  final String emoji;
}

class _GoalPrefOption {
  const _GoalPrefOption(this.id, this.label, this.subtitle);

  final String id;
  final String label;
  final String subtitle;
}

const _foodOptions = [
  _FoodPrefOption('burger', 'Burgers', '🍔'),
  _FoodPrefOption('chicken', 'Chicken', '🍗'),
  _FoodPrefOption('pizza', 'Pizza', '🍕'),
  _FoodPrefOption('breakfast', 'Breakfast', '🥚'),
  _FoodPrefOption('tacos', 'Tacos', '🌮'),
  _FoodPrefOption('wraps', 'Wraps', '🌯'),
  _FoodPrefOption('salads', 'Salads', '🥗'),
  _FoodPrefOption('fries', 'Fries', '🍟'),
  _FoodPrefOption('dessert', 'Dessert', '🍦'),
  _FoodPrefOption('drinks', 'Drinks', '🥤'),
];

const _goalOptions = [
  _GoalPrefOption('save_money', 'Save Money', 'Stretch every dollar'),
  _GoalPrefOption('high_protein', 'High Protein', 'Max protein per dollar'),
  _GoalPrefOption('lean_gains', 'Lean Gains', 'High protein, leaner meals'),
  _GoalPrefOption('big_portions', 'Big Portions', 'Find the biggest baskets'),
  _GoalPrefOption('best_value', 'Best Value', 'Balanced deals that still hit'),
];

class MoreHubScreen extends StatefulWidget {
  const MoreHubScreen({
    super.key,
    required this.accessToken,
    required this.apiService,
    required this.onLogout,
  });

  final String accessToken;
  final ApiService apiService;
  final Future<void> Function() onLogout;

  @override
  State<MoreHubScreen> createState() => _MoreHubScreenState();
}

class _MoreHubScreenState extends State<MoreHubScreen> {
  bool _isLoading = true;
  String? _error;
  UserProfile? _profile;
  List<Friendship> _friends = const [];
  List<Friendship> _requests = const [];

  /// An anonymous visitor (no session) reaches this screen the same as a
  /// signed-in one now that the login wall is gone. `HomeScreen` coerces its
  /// own nullable `accessToken` to `''` for exactly this case (see its doc
  /// comment) — a real Supabase access token is never an empty string, so
  /// this is a reliable signal without reaching into `Supabase.instance`
  /// directly (which throws if never initialized, as in a widget test).
  bool get _isAnonymous => widget.accessToken.isEmpty;

  @override
  void initState() {
    super.initState();
    if (_isAnonymous) {
      // Nothing to fetch — profile/friends RPCs already return null/[] with
      // no session, so skip the round trip and its loading flash entirely.
      _isLoading = false;
    } else {
      _load();
    }
  }

  Future<void> _load() async {
    setState(() {
      _isLoading = true;
      _error = null;
    });

    try {
      // Saved deals and the social feed used to be fetched here too, to
      // preview them on this page. The Saved tab shows both in full, so the
      // hub no longer duplicates them or pays for the two calls.
      final results = await Future.wait([
        widget.apiService.getMyProfile(accessToken: widget.accessToken),
        widget.apiService.getFriends(accessToken: widget.accessToken),
        widget.apiService.getFriendRequests(accessToken: widget.accessToken),
      ]);

      if (!mounted) return;

      setState(() {
        _profile = results[0] as UserProfile?;
        _friends = results[1] as List<Friendship>;
        _requests = results[2] as List<Friendship>;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.toString().replaceFirst('Exception: ', '');
      });
    } finally {
      if (mounted) {
        setState(() {
          _isLoading = false;
        });
      }
    }
  }

  Future<void> _openAndRefresh(Widget screen) async {
    await Navigator.push(context, MaterialPageRoute(builder: (_) => screen));
    await _load();
  }

  void _openSignup(BuildContext context) {
    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (context) => SignupScreen(apiService: widget.apiService),
      ),
    );
  }

  void _openLogin(BuildContext context) {
    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (context) => LoginScreen(apiService: widget.apiService),
      ),
    );
  }

  Future<void> _copyInviteLink() async {
    await Clipboard.setData(const ClipboardData(text: _inviteLink));
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('Invite link copied to clipboard')),
    );
  }

  Future<void> _textInviteLink() async {
    final uri = Uri.parse(
      'sms:&body=${Uri.encodeComponent("Join me on FoodDeals: $_inviteLink")}',
    );
    final launched = await launchUrl(uri);
    if (!mounted || launched) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text('Could not open Messages. Link copied instead.'),
      ),
    );
    await _copyInviteLink();
  }

  /// The user's chosen ranking goal, e.g. "High Protein".
  String? _goalLabel() {
    final goal = _profile?.goal;
    if (goal == null) return null;
    for (final option in _goalOptions) {
      if (option.id == goal) return option.label;
    }
    return null;
  }

  String _preferencesPreview() {
    if (_profile == null) return 'Set food preferences and goals';
    final foods = _profile!.foodPreferences.take(2).join(', ');
    final goal = _goalLabel();
    if (foods.isEmpty && goal == null) {
      return 'Set food preferences and goals';
    }
    return [if (goal != null) goal, if (foods.isNotEmpty) foods].join(' • ');
  }

  void _showInviteSheet() {
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (sheetContext) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(
            AppSpacing.xl,
            0,
            AppSpacing.xl,
            AppSpacing.xl,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('Invite to Eatry', style: AppText.subhead),
              const SizedBox(height: AppSpacing.xs),
              Text(_inviteLink, style: AppText.caption),
              const SizedBox(height: AppSpacing.lg),
              Row(
                children: [
                  Expanded(
                    child: PillButton(
                      label: 'Copy link',
                      icon: Icons.copy,
                      onPressed: () async {
                        Navigator.pop(sheetContext);
                        await _copyInviteLink();
                      },
                    ),
                  ),
                  const SizedBox(width: AppSpacing.md),
                  Expanded(
                    child: PillButton(
                      label: 'Text invite',
                      icon: Icons.sms_outlined,
                      variant: PillVariant.secondary,
                      onPressed: () async {
                        Navigator.pop(sheetContext);
                        await _textInviteLink();
                      },
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final gutter = pageGutter(MediaQuery.of(context).size.width);
    final requests = _requests.length;

    if (_isAnonymous) {
      // No profile, no friends, nothing to log out of — browsing needs no
      // account, so the whole Account/Friends section becomes one prompt.
      return Scaffold(
        backgroundColor: AppColors.lilac,
        body: SafeArea(
          child: ListView(
            padding: EdgeInsets.fromLTRB(
              gutter,
              AppSpacing.lg,
              gutter,
              AppSpacing.xl,
            ),
            children: [
              Text('⚙️ YOUR ACCOUNT', style: AppText.micro),
              const SizedBox(height: 2),
              Text('More', style: AppText.heading),
              const SizedBox(height: AppSpacing.lg),
              _SignInPromptCard(
                onSignup: () => _openSignup(context),
                onLogin: () => _openLogin(context),
              ),
            ],
          ),
        ),
      );
    }

    return Scaffold(
      backgroundColor: AppColors.lilac,
      body: SafeArea(
        child: RefreshIndicator(
          color: AppColors.coral,
          onRefresh: _load,
          child: ListView(
            padding: EdgeInsets.fromLTRB(
              gutter,
              AppSpacing.lg,
              gutter,
              AppSpacing.xl,
            ),
            children: [
              Text('⚙️ YOUR ACCOUNT', style: AppText.micro),
              const SizedBox(height: 2),
              Text('More', style: AppText.heading),
              const SizedBox(height: AppSpacing.lg),
              _ProfileCard(
                profile: _profile,
                goalLabel: _goalLabel(),
                isLoading: _isLoading && _profile == null,
              ),
              if (_error != null) ...[
                const SizedBox(height: AppSpacing.md),
                _LoadFailedNote(message: _error!, onRetry: _load),
              ],
              const SizedBox(height: AppSpacing.xl),
              _SettingsGroup(
                title: 'Account',
                rows: [
                  _SettingsRow(
                    icon: Icons.person_outline,
                    label: 'Edit profile',
                    sub: _profile == null
                        ? 'Username, display name and bio'
                        : '@${_profile!.username} • ${_profile!.displayName}',
                    onTap: () => _openAndRefresh(
                      EditProfileScreen(
                        accessToken: widget.accessToken,
                        apiService: widget.apiService,
                        initialProfile: _profile,
                      ),
                    ),
                  ),
                  _SettingsRow(
                    icon: Icons.tune,
                    label: 'Preferences',
                    sub: _preferencesPreview(),
                    onTap: () => _openAndRefresh(
                      PreferencesScreen(
                        accessToken: widget.accessToken,
                        apiService: widget.apiService,
                        initialProfile: _profile,
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: AppSpacing.xl),
              _SettingsGroup(
                title: 'Friends',
                rows: [
                  _SettingsRow(
                    icon: Icons.group_outlined,
                    label: 'Manage friends',
                    sub: requests > 0
                        ? '$requests pending request${requests == 1 ? '' : 's'}'
                        : '${_friends.length} friend${_friends.length == 1 ? '' : 's'} connected',
                    badge: requests > 0 ? '$requests' : null,
                    onTap: () => _openAndRefresh(
                      FriendsManagementScreen(
                        accessToken: widget.accessToken,
                        apiService: widget.apiService,
                      ),
                    ),
                  ),
                  _SettingsRow(
                    icon: Icons.link,
                    label: 'Invite friends',
                    sub: 'Share your invite link',
                    onTap: _showInviteSheet,
                  ),
                ],
              ),
              const SizedBox(height: AppSpacing.xl),
              _SettingsGroup(
                title: 'App',
                rows: [
                  _SettingsRow(
                    icon: Icons.settings_outlined,
                    label: 'Settings',
                    sub: 'Notifications, privacy, location and app info',
                    onTap: () => _openAndRefresh(
                      SettingsScreen(
                        onLogout: widget.onLogout,
                        accessToken: widget.accessToken,
                        apiService: widget.apiService,
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: AppSpacing.xl),
              // Was buried inside Settings. Logging out is the one thing
              // people come to a More tab looking for.
              _LogOutButton(onLogout: widget.onLogout),
            ],
          ),
        ),
      ),
    );
  }
}

class EditProfileScreen extends StatefulWidget {
  const EditProfileScreen({
    super.key,
    required this.accessToken,
    required this.apiService,
    required this.initialProfile,
  });

  final String accessToken;
  final ApiService apiService;
  final UserProfile? initialProfile;

  @override
  State<EditProfileScreen> createState() => _EditProfileScreenState();
}

class _EditProfileScreenState extends State<EditProfileScreen> {
  late final TextEditingController _usernameController = TextEditingController(
    text: widget.initialProfile?.username ?? '',
  );
  late final TextEditingController _displayNameController =
      TextEditingController(text: widget.initialProfile?.displayName ?? '');
  late final TextEditingController _bioController = TextEditingController(
    text: widget.initialProfile?.bio ?? '',
  );
  bool _isSaving = false;

  @override
  void dispose() {
    _usernameController.dispose();
    _displayNameController.dispose();
    _bioController.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    setState(() => _isSaving = true);
    try {
      await widget.apiService.updateProfile(
        accessToken: widget.accessToken,
        username: _usernameController.text,
        displayName: _displayNameController.text,
        bio: _bioController.text,
      );
      if (!mounted) return;
      Navigator.pop(context);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(e.toString().replaceFirst('Exception: ', ''))),
      );
    } finally {
      if (mounted) {
        setState(() => _isSaving = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return _SettingsShell(
      title: 'Edit Profile',
      action: _isSaving
          ? const SizedBox(
              width: 20,
              height: 20,
              child: CircularProgressIndicator(strokeWidth: 2),
            )
          : TextButton(
              onPressed: _save,
              child: Text(
                'Save',
                style: body.copyWith(
                  color: primary,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          _FormCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _LabeledField(
                  label: 'Username',
                  hint: 'your_name',
                  controller: _usernameController,
                ),
                const SizedBox(height: 16),
                _LabeledField(
                  label: 'Display Name',
                  hint: 'Aadit',
                  controller: _displayNameController,
                ),
                const SizedBox(height: 16),
                _LabeledField(
                  label: 'Bio',
                  hint: 'Chasing the best fast-food macros.',
                  controller: _bioController,
                  minLines: 3,
                  maxLines: 4,
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class PreferencesScreen extends StatefulWidget {
  const PreferencesScreen({
    super.key,
    required this.accessToken,
    required this.apiService,
    required this.initialProfile,
  });

  final String accessToken;
  final ApiService apiService;
  final UserProfile? initialProfile;

  @override
  State<PreferencesScreen> createState() => _PreferencesScreenState();
}

class _PreferencesScreenState extends State<PreferencesScreen> {
  late final Set<String> _selectedFoods;
  String? _selectedGoal;
  bool _isSaving = false;

  @override
  void initState() {
    super.initState();
    _selectedFoods = {...?widget.initialProfile?.foodPreferences};
    _selectedGoal = widget.initialProfile?.goal;
  }

  Future<void> _save() async {
    setState(() => _isSaving = true);
    try {
      await widget.apiService.updateProfile(
        accessToken: widget.accessToken,
        foodPreferences: _selectedFoods.toList(),
        goal: _selectedGoal,
      );
      if (!mounted) return;
      Navigator.pop(context);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(e.toString().replaceFirst('Exception: ', ''))),
      );
    } finally {
      if (mounted) {
        setState(() => _isSaving = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return _SettingsShell(
      title: 'Preferences',
      action: _isSaving
          ? const SizedBox(
              width: 20,
              height: 20,
              child: CircularProgressIndicator(strokeWidth: 2),
            )
          : TextButton(
              onPressed: _save,
              child: Text(
                'Save',
                style: body.copyWith(
                  color: primary,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          _FormCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Food preferences',
                  style: h2.copyWith(fontSize: 20, color: Colors.black87),
                ),
                const SizedBox(height: 10),
                Wrap(
                  spacing: 10,
                  runSpacing: 10,
                  children: _foodOptions.map((option) {
                    final isSelected = _selectedFoods.contains(option.id);
                    return FilterChip(
                      selected: isSelected,
                      onSelected: (selected) {
                        setState(() {
                          if (selected) {
                            _selectedFoods.add(option.id);
                          } else {
                            _selectedFoods.remove(option.id);
                          }
                        });
                      },
                      label: Text('${option.emoji} ${option.label}'),
                      selectedColor: textfieldColor,
                      checkmarkColor: primary,
                    );
                  }).toList(),
                ),
              ],
            ),
          ),
          const SizedBox(height: 12),
          _FormCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Primary goal',
                  style: h2.copyWith(fontSize: 20, color: Colors.black87),
                ),
                const SizedBox(height: 10),
                ..._goalOptions.map((goal) {
                  final isSelected = _selectedGoal == goal.id;
                  return Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: InkWell(
                      borderRadius: BorderRadius.circular(16),
                      onTap: () => setState(() => _selectedGoal = goal.id),
                      child: AnimatedContainer(
                        duration: const Duration(milliseconds: 180),
                        padding: const EdgeInsets.all(14),
                        decoration: BoxDecoration(
                          color: isSelected
                              ? textfieldColor.withValues(alpha: 0.5)
                              : white,
                          borderRadius: BorderRadius.circular(16),
                          border: Border.all(
                            color: isSelected ? primary : textfieldColor,
                            width: 1.4,
                          ),
                        ),
                        child: Row(
                          children: [
                            Icon(
                              isSelected
                                  ? Icons.radio_button_checked
                                  : Icons.radio_button_off,
                              color: isSelected
                                  ? primary
                                  : Colors.black.withValues(alpha: 0.45),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    goal.label,
                                    style: body.copyWith(
                                      fontWeight: FontWeight.w700,
                                      fontSize: 16,
                                    ),
                                  ),
                                  const SizedBox(height: 2),
                                  Text(goal.subtitle, style: body),
                                ],
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  );
                }),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class FriendsManagementScreen extends StatefulWidget {
  const FriendsManagementScreen({
    super.key,
    required this.accessToken,
    required this.apiService,
  });

  final String accessToken;
  final ApiService apiService;

  @override
  State<FriendsManagementScreen> createState() =>
      _FriendsManagementScreenState();
}

class _FriendsManagementScreenState extends State<FriendsManagementScreen> {
  final TextEditingController _usernameController = TextEditingController();
  bool _isLoading = true;
  bool _isSending = false;
  String? _error;
  List<Friendship> _friends = const [];
  List<Friendship> _requests = const [];

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _usernameController.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _isLoading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        widget.apiService.getFriends(accessToken: widget.accessToken),
        widget.apiService.getFriendRequests(accessToken: widget.accessToken),
      ]);
      if (!mounted) return;
      setState(() {
        _friends = results[0];
        _requests = results[1];
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.toString().replaceFirst('Exception: ', '');
      });
    } finally {
      if (mounted) {
        setState(() => _isLoading = false);
      }
    }
  }

  Future<void> _sendRequest() async {
    final username = _usernameController.text.trim();
    if (username.isEmpty) return;
    setState(() => _isSending = true);
    try {
      await widget.apiService.sendFriendRequest(
        accessToken: widget.accessToken,
        username: username,
      );
      _usernameController.clear();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Friend request sent to @$username')),
      );
      await _load();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(e.toString().replaceFirst('Exception: ', ''))),
      );
    } finally {
      if (mounted) {
        setState(() => _isSending = false);
      }
    }
  }

  Future<void> _accept(String username) async {
    await widget.apiService.acceptFriendRequest(
      accessToken: widget.accessToken,
      username: username,
    );
    await _load();
  }

  Future<void> _decline(String username) async {
    await widget.apiService.declineFriendRequest(
      accessToken: widget.accessToken,
      username: username,
    );
    await _load();
  }

  Future<void> _remove(String username) async {
    await widget.apiService.removeFriend(
      accessToken: widget.accessToken,
      username: username,
    );
    await _load();
  }

  @override
  Widget build(BuildContext context) {
    return _SettingsShell(
      title: 'Friends',
      child: RefreshIndicator(
        color: primary,
        onRefresh: _load,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            _FormCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Add a friend by username',
                    style: h2.copyWith(fontSize: 20, color: Colors.black87),
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: _usernameController,
                          decoration: InputDecoration(
                            hintText: 'friend_username',
                            filled: true,
                            fillColor: white,
                            border: OutlineInputBorder(
                              borderRadius: BorderRadius.circular(14),
                              borderSide: BorderSide(color: textfieldColor),
                            ),
                          ),
                        ),
                      ),
                      const SizedBox(width: 10),
                      ElevatedButton(
                        onPressed: _isSending ? null : _sendRequest,
                        style: ElevatedButton.styleFrom(
                          backgroundColor: primary,
                          foregroundColor: white,
                          padding: const EdgeInsets.symmetric(
                            horizontal: 18,
                            vertical: 18,
                          ),
                        ),
                        child: _isSending
                            ? const SizedBox(
                                width: 18,
                                height: 18,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                  color: white,
                                ),
                              )
                            : const Icon(Icons.person_add_alt_1),
                      ),
                    ],
                  ),
                ],
              ),
            ),
            if (_error != null) ...[
              const SizedBox(height: 12),
              Text(_error!, style: body.copyWith(color: Colors.red)),
            ],
            const SizedBox(height: 12),
            _SectionLabel('Requests'),
            if (_isLoading)
              const Padding(
                padding: EdgeInsets.only(bottom: 12),
                child: LinearProgressIndicator(color: primary),
              ),
            if (_requests.isEmpty)
              const _EmptyCard(
                title: 'No pending requests',
                subtitle: 'Incoming requests will show up here.',
              )
            else
              ..._requests.map(
                (friend) => _FriendRequestTile(
                  friendship: friend,
                  onAccept: () => _accept(friend.otherUsername),
                  onDecline: () => _decline(friend.otherUsername),
                ),
              ),
            const SizedBox(height: 12),
            _SectionLabel('Your friends'),
            if (_friends.isEmpty)
              const _EmptyCard(
                title: 'No friends yet',
                subtitle: 'Invite someone and compare deals together.',
              )
            else
              ..._friends.map(
                (friend) => _FriendTile(
                  friendship: friend,
                  onRemove: () => _remove(friend.otherUsername),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class SettingsScreen extends StatefulWidget {
  const SettingsScreen({
    super.key,
    required this.onLogout,
    required this.accessToken,
    required this.apiService,
  });

  final Future<void> Function() onLogout;
  final String accessToken;
  final ApiService apiService;

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  bool _pushEnabled = true;
  bool _locationTips = true;
  bool _shareEats = true;

  @override
  void initState() {
    super.initState();
    _loadSettings();
  }

  Future<void> _loadSettings() async {
    final profile = await widget.apiService.getMyProfile(
      accessToken: widget.accessToken,
    );
    if (!mounted) return;
    setState(() => _shareEats = profile?.shareClaimedMeals ?? true);
  }

  @override
  Widget build(BuildContext context) {
    return _SettingsShell(
      title: 'Settings',
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          _FormCard(
            child: Column(
              children: [
                SwitchListTile(
                  value: _pushEnabled,
                  activeThumbColor: primary,
                  title: const Text('Deal alerts'),
                  subtitle: const Text('Get notified when better deals appear'),
                  onChanged: (value) {
                    setState(() => _pushEnabled = value);
                  },
                ),
                const Divider(),
                SwitchListTile(
                  value: _locationTips,
                  activeThumbColor: primary,
                  title: const Text('Nearby recommendations'),
                  subtitle: const Text('Use location to surface closer deals'),
                  onChanged: (value) {
                    setState(() => _locationTips = value);
                  },
                ),
                const Divider(),
                SwitchListTile(
                  value: _shareEats,
                  activeThumbColor: primary,
                  title: const Text('Share what I eat'),
                  subtitle: const Text(
                    'Allow claimed meals to appear in your social activity feed',
                  ),
                  onChanged: (value) async {
                    final messenger = ScaffoldMessenger.of(context);
                    setState(() => _shareEats = value);
                    try {
                      await widget.apiService.updateProfile(
                        accessToken: widget.accessToken,
                        shareClaimedMeals: value,
                      );
                    } catch (_) {
                      if (!mounted) return;
                      setState(() => _shareEats = !value);
                      messenger.showSnackBar(
                        const SnackBar(
                          content: Text(
                            'Could not update privacy setting right now.',
                          ),
                        ),
                      );
                    }
                  },
                ),
              ],
            ),
          ),
          const SizedBox(height: 12),
          _FormCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'About',
                  style: h2.copyWith(fontSize: 20, color: Colors.black87),
                ),
                const SizedBox(height: 8),
                Text(
                  'FoodDeals helps you find the best-value nearby fast-food deals, compare macros, and share favorites with friends.',
                  style: body.copyWith(color: Colors.black54, fontSize: 15),
                ),
                const SizedBox(height: 16),
                SizedBox(
                  width: double.infinity,
                  child: ElevatedButton.icon(
                    onPressed: () async {
                      final navigator = Navigator.of(context);
                      await widget.onLogout();
                      if (!mounted) return;
                      navigator.pop();
                    },
                    style: ElevatedButton.styleFrom(
                      backgroundColor: Colors.black87,
                      foregroundColor: white,
                    ),
                    icon: const Icon(Icons.logout),
                    label: const Text('Log Out'),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _SettingsShell extends StatelessWidget {
  const _SettingsShell({required this.title, required this.child, this.action});

  final String title;
  final Widget child;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFFF7F3FB),
      appBar: AppBar(
        backgroundColor: const Color(0xFFF7F3FB),
        elevation: 0,
        surfaceTintColor: Colors.transparent,
        title: Text(
          title,
          style: h2.copyWith(fontSize: 26, color: Colors.black87),
        ),
        actions: [
          if (action != null)
            Padding(padding: const EdgeInsets.only(right: 8), child: action!),
        ],
      ),
      body: child,
    );
  }
}

/// Who you are signed in as, and what the app is ranking for you.
///
/// Was a peach gradient panel with three count pills — friends, requests,
/// saved — which turned an identity card into a scoreboard. The counts now sit
/// on the rows they belong to.
class _ProfileCard extends StatelessWidget {
  const _ProfileCard({
    required this.profile,
    required this.goalLabel,
    required this.isLoading,
  });

  final UserProfile? profile;
  final String? goalLabel;
  final bool isLoading;

  @override
  Widget build(BuildContext context) {
    final displayName = profile?.displayName.isNotEmpty == true
        ? profile!.displayName
        : 'Finish your profile';
    final subtitle = profile == null
        ? 'Add a username and preferences to personalise your deals.'
        : '@${profile!.username}${goalLabel == null ? '' : ' • $goalLabel mode'}';

    return Container(
      padding: const EdgeInsets.all(AppSpacing.lg),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: AppRadius.cardBorder,
        border: Border.all(color: AppColors.hairline),
        boxShadow: AppShadows.card,
      ),
      child: Row(
        children: [
          Container(
            width: 56,
            height: 56,
            decoration: const BoxDecoration(
              color: AppColors.coral,
              shape: BoxShape.circle,
            ),
            alignment: Alignment.center,
            child: Text(
              displayName[0].toUpperCase(),
              style: AppText.heading.copyWith(color: Colors.white),
            ),
          ),
          const SizedBox(width: AppSpacing.lg),
          Expanded(
            child: isLoading
                ? const Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      SkeletonBox(width: 140, height: 16),
                      SizedBox(height: AppSpacing.sm),
                      SkeletonBox(width: 180, height: 12),
                    ],
                  )
                : Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(
                        displayName,
                        style: AppText.subhead,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                      const SizedBox(height: 2),
                      Text(
                        subtitle,
                        style: AppText.caption,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ],
                  ),
          ),
        ],
      ),
    );
  }
}

class _SignInPromptCard extends StatelessWidget {
  const _SignInPromptCard({required this.onSignup, required this.onLogin});

  final VoidCallback onSignup;
  final VoidCallback onLogin;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(AppSpacing.lg),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: AppRadius.cardBorder,
        border: Border.all(color: AppColors.hairline),
        boxShadow: AppShadows.card,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Text('Browsing without an account', style: AppText.subhead),
          const SizedBox(height: 2),
          Text(
            'Sign in to save deals, track brands, and add friends.',
            style: AppText.caption,
          ),
          const SizedBox(height: AppSpacing.lg),
          Row(
            children: [
              Expanded(
                child: PillButton(label: 'Sign up', onPressed: onSignup),
              ),
              const SizedBox(width: AppSpacing.md),
              Expanded(
                child: PillButton(
                  label: 'Log in',
                  variant: PillVariant.secondary,
                  onPressed: onLogin,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

/// A titled group of settings rows on one white card.
class _SettingsGroup extends StatelessWidget {
  const _SettingsGroup({required this.title, required this.rows});

  final String title;
  final List<Widget> rows;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: const EdgeInsets.only(left: AppSpacing.xs),
          child: Text(title.toUpperCase(), style: AppText.micro),
        ),
        const SizedBox(height: AppSpacing.sm),
        ClipRRect(
          borderRadius: AppRadius.blockBorder,
          child: Container(
            color: AppColors.surface,
            child: Column(
              children: [
                for (var i = 0; i < rows.length; i++) ...[
                  if (i > 0)
                    const Divider(height: 1, indent: 56, color: Color(0x0F000000)),
                  rows[i],
                ],
              ],
            ),
          ),
        ),
      ],
    );
  }
}

/// One tappable line inside a [_SettingsGroup].
class _SettingsRow extends StatelessWidget {
  const _SettingsRow({
    required this.icon,
    required this.label,
    required this.onTap,
    this.sub,
    this.badge,
  });

  final IconData icon;
  final String label;
  final String? sub;

  /// A count worth interrupting for — pending friend requests.
  final String? badge;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(
          horizontal: AppSpacing.lg,
          vertical: 14,
        ),
        child: Row(
          children: [
            Icon(icon, size: 18, color: AppColors.coral),
            const SizedBox(width: AppSpacing.md),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(label, style: AppText.bodyStrong),
                  if (sub != null) ...[
                    const SizedBox(height: 2),
                    Text(
                      sub!,
                      style: AppText.caption,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ],
                ],
              ),
            ),
            if (badge != null) ...[
              const SizedBox(width: AppSpacing.sm),
              Container(
                width: 20,
                height: 20,
                decoration: const BoxDecoration(
                  color: AppColors.coral,
                  shape: BoxShape.circle,
                ),
                alignment: Alignment.center,
                child: Text(
                  badge!,
                  style: AppText.micro.copyWith(
                    color: Colors.white,
                    letterSpacing: 0,
                  ),
                ),
              ),
            ],
            const SizedBox(width: AppSpacing.sm),
            const Icon(
              Icons.chevron_right,
              size: 18,
              color: AppColors.inkFaint,
            ),
          ],
        ),
      ),
    );
  }
}

/// The profile call failed. The rows below still work, so this is a note
/// rather than a full-page error.
class _LoadFailedNote extends StatelessWidget {
  const _LoadFailedNote({required this.message, required this.onRetry});

  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(
        AppSpacing.lg,
        AppSpacing.sm,
        AppSpacing.sm,
        AppSpacing.sm,
      ),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: AppRadius.blockBorder,
        border: Border.all(color: AppColors.hairline),
      ),
      child: Row(
        children: [
          Expanded(
            child: Text(
              "Couldn't load your profile: $message",
              style: AppText.caption,
            ),
          ),
          TextButton(onPressed: onRetry, child: const Text('Retry')),
        ],
      ),
    );
  }
}

class _LogOutButton extends StatelessWidget {
  const _LogOutButton({required this.onLogout});

  final Future<void> Function() onLogout;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: const Color(0xFFFFF0F0),
      borderRadius: AppRadius.pill,
      child: InkWell(
        onTap: onLogout,
        borderRadius: AppRadius.pill,
        child: Container(
          height: 52,
          alignment: Alignment.center,
          child: Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              const Icon(
                Icons.logout,
                size: 16,
                color: AppColors.destructive,
              ),
              const SizedBox(width: AppSpacing.sm),
              Text(
                'Log Out',
                style: AppText.bodyStrong.copyWith(
                  color: AppColors.destructive,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Heading above a list, on the friends screen.
class _SectionLabel extends StatelessWidget {
  const _SectionLabel(this.label);

  final String label;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(AppSpacing.xs, 0, 0, AppSpacing.sm),
      child: Text(label.toUpperCase(), style: AppText.micro),
    );
  }
}

class _FormCard extends StatelessWidget {
  const _FormCard({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: white,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: textfieldColor, width: 1.2),
      ),
      child: child,
    );
  }
}

class _LabeledField extends StatelessWidget {
  const _LabeledField({
    required this.label,
    required this.hint,
    required this.controller,
    this.minLines,
    this.maxLines = 1,
  });

  final String label;
  final String hint;
  final TextEditingController controller;
  final int? minLines;
  final int maxLines;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: body.copyWith(
            color: Colors.black87,
            fontWeight: FontWeight.w700,
          ),
        ),
        const SizedBox(height: 6),
        TextField(
          controller: controller,
          minLines: minLines,
          maxLines: maxLines,
          decoration: InputDecoration(
            hintText: hint,
            filled: true,
            fillColor: const Color(0xFFFFF7F4),
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(14),
              borderSide: BorderSide(color: textfieldColor),
            ),
          ),
        ),
      ],
    );
  }
}

class _FriendTile extends StatelessWidget {
  const _FriendTile({required this.friendship, required this.onRemove});

  final Friendship friendship;
  final Future<void> Function() onRemove;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: _FormCard(
        child: Row(
          children: [
            CircleAvatar(
              backgroundColor: textfieldColor,
              child: Text(
                (friendship.otherDisplayName.isNotEmpty
                        ? friendship.otherDisplayName[0]
                        : friendship.otherUsername[0])
                    .toUpperCase(),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    friendship.otherDisplayName,
                    style: body.copyWith(
                      fontWeight: FontWeight.w700,
                      fontSize: 16,
                    ),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    '@${friendship.otherUsername}',
                    style: body.copyWith(color: Colors.black54),
                  ),
                ],
              ),
            ),
            TextButton(
              onPressed: () {
                onRemove();
              },
              child: const Text('Remove'),
            ),
          ],
        ),
      ),
    );
  }
}

class _FriendRequestTile extends StatelessWidget {
  const _FriendRequestTile({
    required this.friendship,
    required this.onAccept,
    required this.onDecline,
  });

  final Friendship friendship;
  final Future<void> Function() onAccept;
  final Future<void> Function() onDecline;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: _FormCard(
        child: Column(
          children: [
            Row(
              children: [
                CircleAvatar(
                  backgroundColor: textfieldColor,
                  child: Text(
                    (friendship.otherDisplayName.isNotEmpty
                            ? friendship.otherDisplayName[0]
                            : friendship.otherUsername[0])
                        .toUpperCase(),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        friendship.otherDisplayName,
                        style: body.copyWith(
                          fontWeight: FontWeight.w700,
                          fontSize: 16,
                        ),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        '@${friendship.otherUsername}',
                        style: body.copyWith(color: Colors.black54),
                      ),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: ElevatedButton(
                    onPressed: () {
                      onAccept();
                    },
                    style: ElevatedButton.styleFrom(
                      backgroundColor: primary,
                      foregroundColor: white,
                    ),
                    child: const Text('Accept'),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: OutlinedButton(
                    onPressed: () {
                      onDecline();
                    },
                    child: const Text('Decline'),
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _EmptyCard extends StatelessWidget {
  const _EmptyCard({required this.title, required this.subtitle});

  final String title;
  final String subtitle;

  @override
  Widget build(BuildContext context) {
    return _FormCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            title,
            style: body.copyWith(fontWeight: FontWeight.w700, fontSize: 16),
          ),
          const SizedBox(height: 4),
          Text(subtitle, style: body.copyWith(color: Colors.black54)),
        ],
      ),
    );
  }
}
