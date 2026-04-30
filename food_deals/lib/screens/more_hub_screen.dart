import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:food_deals/constants.dart';
import 'package:food_deals/services/api_service.dart';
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
  List<SavedDeal> _savedDeals = const [];
  List<FeedEvent> _feedEvents = const [];

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _isLoading = true;
      _error = null;
    });

    try {
      final results = await Future.wait([
        widget.apiService.getMyProfile(accessToken: widget.accessToken),
        widget.apiService.getFriends(accessToken: widget.accessToken),
        widget.apiService.getFriendRequests(accessToken: widget.accessToken),
        widget.apiService.getSavedDeals(
          accessToken: widget.accessToken,
          limit: 3,
        ),
        widget.apiService.getSocialFeed(
          accessToken: widget.accessToken,
          limit: 3,
        ),
      ]);

      if (!mounted) return;

      setState(() {
        _profile = results[0] as UserProfile?;
        _friends = results[1] as List<Friendship>;
        _requests = results[2] as List<Friendship>;
        _savedDeals = results[3] as List<SavedDeal>;
        _feedEvents = results[4] as List<FeedEvent>;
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

  String _preferencesPreview() {
    if (_profile == null) return 'Set food preferences and goals';
    final foods = _profile!.foodPreferences.take(2).join(', ');
    String? goal;
    for (final option in _goalOptions) {
      if (option.id == _profile!.goal) {
        goal = option.label;
        break;
      }
    }
    if (foods.isEmpty && goal == null) {
      return 'Set food preferences and goals';
    }
    return [if (goal != null) goal, if (foods.isNotEmpty) foods].join(' • ');
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFFF7F3FB),
      body: SafeArea(
        child: RefreshIndicator(
          color: primary,
          onRefresh: _load,
          child: ListView(
            padding: const EdgeInsets.fromLTRB(16, 18, 16, 30),
            children: [
              Text(
                'More',
                style: h2.copyWith(fontSize: 34, color: Colors.black87),
              ),
              const SizedBox(height: 6),
              Text(
                'Profile, friends, invites, and your app preferences.',
                style: body.copyWith(color: Colors.black54, fontSize: 15),
              ),
              const SizedBox(height: 18),
              if (_isLoading)
                const Padding(
                  padding: EdgeInsets.only(bottom: 12),
                  child: LinearProgressIndicator(color: primary),
                ),
              if (_error != null)
                Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: Text(_error!, style: body.copyWith(color: Colors.red)),
                ),
              _ProfileHero(
                profile: _profile,
                requestsCount: _requests.length,
                friendsCount: _friends.length,
                savedCount: _savedDeals.length,
              ),
              const SizedBox(height: 16),
              _SectionLabel('Account'),
              _ActionCard(
                icon: Icons.person_outline,
                title: 'Edit Profile',
                subtitle: _profile == null
                    ? 'Set your username, display name, and bio'
                    : '@${_profile!.username} • ${_profile!.displayName}',
                onTap: () => _openAndRefresh(
                  EditProfileScreen(
                    accessToken: widget.accessToken,
                    apiService: widget.apiService,
                    initialProfile: _profile,
                  ),
                ),
              ),
              _ActionCard(
                icon: Icons.tune,
                title: 'Preferences',
                subtitle: _preferencesPreview(),
                onTap: () => _openAndRefresh(
                  PreferencesScreen(
                    accessToken: widget.accessToken,
                    apiService: widget.apiService,
                    initialProfile: _profile,
                  ),
                ),
              ),
              const SizedBox(height: 12),
              _SectionLabel('Social'),
              _ActionCard(
                icon: Icons.group_outlined,
                title: 'Manage Friends',
                subtitle: _requests.isNotEmpty
                    ? '${_requests.length} pending request${_requests.length == 1 ? '' : 's'}'
                    : '${_friends.length} friend${_friends.length == 1 ? '' : 's'} connected',
                badgeText: _requests.isNotEmpty ? '${_requests.length}' : null,
                onTap: () => _openAndRefresh(
                  FriendsManagementScreen(
                    accessToken: widget.accessToken,
                    apiService: widget.apiService,
                  ),
                ),
              ),
              _ActionCard(
                icon: Icons.link,
                title: 'Invite Friends',
                subtitle: 'Share a link or copy it to your clipboard',
                onTap: () => showModalBottomSheet<void>(
                  context: context,
                  showDragHandle: true,
                  builder: (context) => SafeArea(
                    child: Padding(
                      padding: const EdgeInsets.all(20),
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'Invite to FoodDeals',
                            style: h2.copyWith(
                              fontSize: 24,
                              color: Colors.black87,
                            ),
                          ),
                          const SizedBox(height: 8),
                          Text(
                            _inviteLink,
                            style: body.copyWith(
                              color: Colors.black54,
                              fontSize: 15,
                            ),
                          ),
                          const SizedBox(height: 16),
                          Row(
                            children: [
                              Expanded(
                                child: ElevatedButton.icon(
                                  onPressed: () async {
                                    Navigator.pop(context);
                                    await _copyInviteLink();
                                  },
                                  style: ElevatedButton.styleFrom(
                                    backgroundColor: primary,
                                    foregroundColor: white,
                                  ),
                                  icon: const Icon(Icons.copy),
                                  label: const Text('Copy Link'),
                                ),
                              ),
                              const SizedBox(width: 12),
                              Expanded(
                                child: OutlinedButton.icon(
                                  onPressed: () async {
                                    Navigator.pop(context);
                                    await _textInviteLink();
                                  },
                                  icon: const Icon(Icons.sms_outlined),
                                  label: const Text('Text Invite'),
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 12),
              _SectionLabel('Saved'),
              if (_savedDeals.isEmpty)
                _EmptyCard(
                  title: 'No saved deals yet',
                  subtitle:
                      'Bookmark a deal from the feed and it will show here.',
                )
              else
                ..._savedDeals.map((deal) => _SavedDealTile(savedDeal: deal)),
              const SizedBox(height: 12),
              _SectionLabel('Recent Activity'),
              if (_feedEvents.isEmpty)
                const _EmptyCard(
                  title: 'No social activity yet',
                  subtitle:
                      'When you and your friends save deals, activity will show here.',
                )
              else
                ..._feedEvents.map((event) => _FeedEventTile(event: event)),
              const SizedBox(height: 12),
              _SectionLabel('App'),
              _ActionCard(
                icon: Icons.settings_outlined,
                title: 'Settings',
                subtitle: 'Notifications, privacy, location, and app info',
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

class _ProfileHero extends StatelessWidget {
  const _ProfileHero({
    required this.profile,
    required this.requestsCount,
    required this.friendsCount,
    required this.savedCount,
  });

  final UserProfile? profile;
  final int requestsCount;
  final int friendsCount;
  final int savedCount;

  @override
  Widget build(BuildContext context) {
    final displayName = profile?.displayName.isNotEmpty == true
        ? profile!.displayName
        : 'Finish your profile';
    String? goalLabel;
    if (profile?.goal != null) {
      for (final option in _goalOptions) {
        if (option.id == profile!.goal) {
          goalLabel = option.label;
          break;
        }
      }
    }
    final subtitle = profile == null
        ? 'Add your username and preferences to personalize your app.'
        : '@${profile!.username}${goalLabel != null && goalLabel.isNotEmpty ? ' • $goalLabel' : ''}';

    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        gradient: const LinearGradient(
          colors: [Color(0xFFFFC5B0), Color(0xFFF8A17D)],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        borderRadius: BorderRadius.circular(24),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              CircleAvatar(
                radius: 28,
                backgroundColor: white.withValues(alpha: 0.85),
                child: Text(
                  (displayName.isNotEmpty ? displayName[0] : 'F').toUpperCase(),
                  style: h2.copyWith(fontSize: 24),
                ),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      displayName,
                      style: h2.copyWith(fontSize: 24, color: Colors.black87),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      subtitle,
                      style: body.copyWith(
                        color: Colors.black87.withValues(alpha: 0.7),
                        fontSize: 14,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
          Row(
            children: [
              _StatPill(label: 'Friends', value: '$friendsCount'),
              const SizedBox(width: 10),
              _StatPill(label: 'Requests', value: '$requestsCount'),
              const SizedBox(width: 10),
              _StatPill(label: 'Saved', value: '$savedCount'),
            ],
          ),
        ],
      ),
    );
  }
}

class _ActionCard extends StatelessWidget {
  const _ActionCard({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.onTap,
    this.badgeText,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final VoidCallback onTap;
  final String? badgeText;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Material(
        color: white,
        borderRadius: BorderRadius.circular(18),
        child: InkWell(
          borderRadius: BorderRadius.circular(18),
          onTap: onTap,
          child: Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(18),
              border: Border.all(color: textfieldColor, width: 1.2),
            ),
            child: Row(
              children: [
                Container(
                  width: 44,
                  height: 44,
                  decoration: BoxDecoration(
                    color: textfieldColor.withValues(alpha: 0.45),
                    borderRadius: BorderRadius.circular(14),
                  ),
                  child: Icon(icon, color: primary),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        title,
                        style: body.copyWith(
                          fontWeight: FontWeight.w700,
                          fontSize: 16,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        subtitle,
                        style: body.copyWith(color: Colors.black54),
                      ),
                    ],
                  ),
                ),
                if (badgeText != null)
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 10,
                      vertical: 6,
                    ),
                    decoration: BoxDecoration(
                      color: primary,
                      borderRadius: BorderRadius.circular(999),
                    ),
                    child: Text(
                      badgeText!,
                      style: body.copyWith(
                        color: white,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                const SizedBox(width: 8),
                const Icon(Icons.chevron_right, color: Colors.black45),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _SectionLabel extends StatelessWidget {
  const _SectionLabel(this.label);

  final String label;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(4, 0, 0, 10),
      child: Text(
        label,
        style: body.copyWith(
          color: Colors.black54,
          fontWeight: FontWeight.w700,
          fontSize: 13,
          letterSpacing: 0.3,
        ),
      ),
    );
  }
}

class _StatPill extends StatelessWidget {
  const _StatPill({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 12),
        decoration: BoxDecoration(
          color: white.withValues(alpha: 0.82),
          borderRadius: BorderRadius.circular(16),
        ),
        child: Column(
          children: [
            Text(
              value,
              style: h2.copyWith(fontSize: 18, color: Colors.black87),
            ),
            const SizedBox(height: 2),
            Text(label, style: body.copyWith(color: Colors.black54)),
          ],
        ),
      ),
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

class _SavedDealTile extends StatelessWidget {
  const _SavedDealTile({required this.savedDeal});

  final SavedDeal savedDeal;

  String _brandLabel() {
    if (savedDeal.brandName.trim().isNotEmpty) {
      return savedDeal.brandName.trim();
    }
    if (savedDeal.brandSlug.trim().isEmpty) {
      return 'Brand unavailable';
    }
    return savedDeal.brandSlug
        .trim()
        .replaceAll('_', ' ')
        .split(' ')
        .where((part) => part.isNotEmpty)
        .map((part) => '${part[0].toUpperCase()}${part.substring(1)}')
        .join(' ');
  }

  String _titleLabel(String brandLabel) {
    if (savedDeal.dealTitle.trim().isNotEmpty) {
      return savedDeal.dealTitle.trim();
    }
    if (brandLabel.isNotEmpty && brandLabel != 'Brand unavailable') {
      return '$brandLabel deal';
    }
    return 'Saved deal #${savedDeal.dealId}';
  }

  @override
  Widget build(BuildContext context) {
    final brandLabel = _brandLabel();
    final titleLabel = _titleLabel(brandLabel);
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: _FormCard(
        child: Row(
          children: [
            Container(
              width: 42,
              height: 42,
              decoration: BoxDecoration(
                color: textfieldColor.withValues(alpha: 0.5),
                borderRadius: BorderRadius.circular(12),
              ),
              child: const Icon(Icons.bookmark, color: primary),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    titleLabel,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: body.copyWith(
                      fontWeight: FontWeight.w700,
                      fontSize: 15,
                    ),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    brandLabel,
                    style: body.copyWith(color: Colors.black54),
                  ),
                ],
              ),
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

class _FeedEventTile extends StatelessWidget {
  const _FeedEventTile({required this.event});

  final FeedEvent event;

  String _description() {
    switch (event.eventType) {
      case 'saved_deal':
        return 'saved ${event.dealTitle ?? 'a deal'}';
      case 'sent_friend_request':
        return 'sent a friend request to @${event.targetUsername ?? 'someone'}';
      case 'accepted_friend_request':
        return 'became friends with @${event.targetUsername ?? 'someone'}';
      default:
        return event.eventType.replaceAll('_', ' ');
    }
  }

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
                (event.actorDisplayName.isNotEmpty
                        ? event.actorDisplayName[0]
                        : event.actorUsername[0])
                    .toUpperCase(),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    event.actorDisplayName,
                    style: body.copyWith(
                      fontWeight: FontWeight.w700,
                      fontSize: 15,
                    ),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    _description(),
                    style: body.copyWith(color: Colors.black54),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
