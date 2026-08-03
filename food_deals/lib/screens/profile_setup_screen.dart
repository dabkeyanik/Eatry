import 'package:flutter/material.dart';
import 'package:food_deals/constants.dart';
import 'package:food_deals/screens/home_screen.dart';
import 'package:food_deals/services/api_service.dart';
import 'package:food_deals/widgets/responsive.dart';

// ─────────────────────────────────────────────────────────────────────────────
// Data models for preference options
// ─────────────────────────────────────────────────────────────────────────────

class _FoodTag {
  const _FoodTag({required this.emoji, required this.label, required this.id});
  final String emoji;
  final String label;
  final String id;
}

class _GoalOption {
  const _GoalOption({
    required this.emoji,
    required this.label,
    required this.sublabel,
    required this.id,
    required this.metric,
  });
  final String emoji;
  final String label;
  final String sublabel;
  final String id;
  final String metric; // maps to the API metric param
}

const _kFoodTags = [
  _FoodTag(emoji: '🍔', label: 'Burgers', id: 'burger'),
  _FoodTag(emoji: '🍗', label: 'Chicken', id: 'chicken'),
  _FoodTag(emoji: '🌮', label: 'Tacos', id: 'tacos'),
  _FoodTag(emoji: '🍕', label: 'Pizza', id: 'pizza'),
  _FoodTag(emoji: '🌯', label: 'Wraps', id: 'wraps'),
  _FoodTag(emoji: '🥗', label: 'Salads', id: 'salads'),
  _FoodTag(emoji: '🥚', label: 'Breakfast', id: 'breakfast'),
  _FoodTag(emoji: '🍟', label: 'Fries', id: 'fries'),
  _FoodTag(emoji: '🌭', label: 'Hot Dogs', id: 'hotdog'),
  _FoodTag(emoji: '🥩', label: 'Steak', id: 'steak'),
  _FoodTag(emoji: '🍦', label: 'Dessert', id: 'dessert'),
  _FoodTag(emoji: '🥤', label: 'Drinks', id: 'drinks'),
];

const _kGoalOptions = [
  _GoalOption(
    emoji: '💰',
    label: 'Save Money',
    sublabel: 'Get the most out of every dollar',
    id: 'save_money',
    metric: 'calories',
  ),
  _GoalOption(
    emoji: '💪',
    label: 'High Protein',
    sublabel: 'Maximize protein per dollar',
    id: 'high_protein',
    metric: 'protein',
  ),
  _GoalOption(
    emoji: '⚡',
    label: 'Lean Gains',
    sublabel: 'Best protein per calorie',
    id: 'lean_gains',
    metric: 'lean_protein',
  ),
  _GoalOption(
    emoji: '🍽️',
    label: 'Big Portions',
    sublabel: 'Most food for your buck',
    id: 'big_portions',
    metric: 'calories',
  ),
  _GoalOption(
    emoji: '🎯',
    label: 'Best Value',
    sublabel: 'Balanced nutrition and price',
    id: 'best_value',
    metric: 'protein',
  ),
];

// ─────────────────────────────────────────────────────────────────────────────
// ProfileSetupScreen — orchestrates the 4-step onboarding PageView
// ─────────────────────────────────────────────────────────────────────────────

class ProfileSetupScreen extends StatefulWidget {
  const ProfileSetupScreen({
    super.key,
    required this.accessToken,
    required this.apiService,
    this.enableLocationLookup = true,
    this.enableMap = true,
  });

  final String accessToken;
  final ApiService apiService;
  final bool enableLocationLookup;
  final bool enableMap;

  @override
  State<ProfileSetupScreen> createState() => _ProfileSetupScreenState();
}

class _ProfileSetupScreenState extends State<ProfileSetupScreen> {
  final _pageController = PageController();
  int _currentPage = 0;
  static const _totalPages = 4;

  // Page 1
  final _usernameController = TextEditingController();
  String? _usernameError;

  // Page 2
  final _nameController = TextEditingController();

  // Page 3
  final Set<String> _selectedFoods = {};

  // Page 4
  String? _selectedGoalId;

  bool _isLoading = false;

  @override
  void dispose() {
    _pageController.dispose();
    _usernameController.dispose();
    _nameController.dispose();
    super.dispose();
  }

  // ── Helpers ─────────────────────────────────────────────────────────────────

  void _animateToPage(int page) {
    _pageController.animateToPage(
      page,
      duration: const Duration(milliseconds: 380),
      curve: Curves.easeInOut,
    );
  }

  bool _validateUsername() {
    final v = _usernameController.text.trim().toLowerCase();
    final re = RegExp(r'^[a-z0-9_]{3,30}$');
    if (v.isEmpty) {
      setState(() => _usernameError = 'Username is required');
      return false;
    }
    if (!re.hasMatch(v)) {
      setState(
        () => _usernameError =
            '3–30 chars: lowercase letters, numbers, underscores',
      );
      return false;
    }
    setState(() => _usernameError = null);
    return true;
  }

  String _goalMetric() {
    final goal = _kGoalOptions
        .where((g) => g.id == _selectedGoalId)
        .firstOrNull;
    return goal?.metric ?? 'lean_protein';
  }

  Future<void> _finish() async {
    if (_isLoading) return;
    setState(() => _isLoading = true);

    try {
      final username = _usernameController.text.trim().toLowerCase();
      final displayName = _nameController.text.trim();

      await widget.apiService.createProfile(
        accessToken: widget.accessToken,
        username: username,
        displayName: displayName.isEmpty ? username : displayName,
        foodPreferences: _selectedFoods.toList(),
        goal: _selectedGoalId,
      );

      if (!mounted) return;

      Navigator.pushReplacement(
        context,
        MaterialPageRoute(
          builder: (_) => HomeScreen(
            accessToken: widget.accessToken,
            apiService: widget.apiService,
            enableLocationLookup: widget.enableLocationLookup,
            enableMap: widget.enableMap,
            initialMetric: _goalMetric(),
          ),
        ),
      );
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(e.toString().replaceFirst('Exception: ', ''))),
        );
      }
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  // ── Build ────────────────────────────────────────────────────────────────────

  @override
  Widget build(BuildContext context) {
    return PhoneColumn(
      child: Scaffold(
        backgroundColor: Colors.white,
        body: SafeArea(
          child: Column(
            children: [
              _StepProgressBar(current: _currentPage, total: _totalPages),
              Expanded(
                child: PageView(
                  controller: _pageController,
                  physics: const NeverScrollableScrollPhysics(),
                  onPageChanged: (i) => setState(() => _currentPage = i),
                  children: [
                    // ── Step 1: Username ─────────────────────────────────────
                    _PageScaffold(
                      title: 'Pick a username',
                      subtitle:
                          'This is how friends will find and recognise you.',
                      cta: 'Continue',
                      onCta: () {
                        if (_validateUsername()) _animateToPage(1);
                      },
                      child: _UsernameField(
                        controller: _usernameController,
                        error: _usernameError,
                        onSubmit: () {
                          if (_validateUsername()) _animateToPage(1);
                        },
                      ),
                    ),

                    // ── Step 2: Display name ──────────────────────────────────
                    _PageScaffold(
                      title: 'What should we\ncall you?',
                      subtitle:
                          'This is the name your friends will see — first name is fine.',
                      cta: 'Continue',
                      onCta: () => _animateToPage(2),
                      child: _NameField(
                        controller: _nameController,
                        onSubmit: () => _animateToPage(2),
                      ),
                    ),

                    // ── Step 3: Food preferences ──────────────────────────────
                    _PageScaffold(
                      title: "What food are\nyou into?",
                      subtitle:
                          "Pick anything that looks good. We'll surface those deals first.",
                      cta: _selectedFoods.isEmpty ? 'Skip for now' : 'Continue',
                      onCta: () => _animateToPage(3),
                      skipLabel: 'Skip',
                      onSkip: _finish,
                      child: _FoodGrid(
                        selected: _selectedFoods,
                        onToggle: (id) => setState(
                          () => _selectedFoods.contains(id)
                              ? _selectedFoods.remove(id)
                              : _selectedFoods.add(id),
                        ),
                      ),
                    ),

                    // ── Step 4: Goals ────────────────────────────────────────
                    _PageScaffold(
                      title: "What's your\nmain goal?",
                      subtitle:
                          "We'll set your default feed to match. Change it anytime.",
                      cta: "Let's go!",
                      onCta: _finish,
                      skipLabel: 'Skip',
                      onSkip: _finish,
                      isLoading: _isLoading,
                      child: _GoalList(
                        selectedId: _selectedGoalId,
                        onSelect: (id) => setState(() => _selectedGoalId = id),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Step progress bar
// ─────────────────────────────────────────────────────────────────────────────

class _StepProgressBar extends StatelessWidget {
  const _StepProgressBar({required this.current, required this.total});
  final int current;
  final int total;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(24, 20, 24, 0),
      child: Row(
        children: List.generate(total, (i) {
          final filled = i <= current;
          return Expanded(
            child: AnimatedContainer(
              duration: const Duration(milliseconds: 300),
              height: 4,
              margin: EdgeInsets.only(right: i < total - 1 ? 6 : 0),
              decoration: BoxDecoration(
                color: filled ? primary : const Color(0xFFECECEC),
                borderRadius: BorderRadius.circular(2),
              ),
            ),
          );
        }),
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Shared page scaffold: title / subtitle / scrollable body / CTA / skip
// ─────────────────────────────────────────────────────────────────────────────

class _PageScaffold extends StatelessWidget {
  const _PageScaffold({
    required this.title,
    required this.subtitle,
    required this.child,
    required this.cta,
    required this.onCta,
    this.skipLabel,
    this.onSkip,
    this.isLoading = false,
  });

  final String title;
  final String subtitle;
  final Widget child;
  final String cta;
  final VoidCallback onCta;
  final String? skipLabel;
  final VoidCallback? onSkip;
  final bool isLoading;

  @override
  Widget build(BuildContext context) {
    return Stack(
      children: [
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 28),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const SizedBox(height: 36),
              Text(title, style: h1.copyWith(fontSize: 28, height: 1.25)),
              const SizedBox(height: 10),
              Text(
                subtitle,
                style: const TextStyle(
                  fontSize: 15,
                  color: Colors.black45,
                  height: 1.5,
                ),
              ),
              const SizedBox(height: 28),
              Expanded(child: child),
              const SizedBox(height: 16),
              SizedBox(
                width: double.infinity,
                height: 56,
                child: ElevatedButton(
                  onPressed: isLoading ? null : onCta,
                  style: ElevatedButton.styleFrom(
                    backgroundColor: primary,
                    disabledBackgroundColor: primary.withValues(alpha: 0.4),
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(30),
                    ),
                    elevation: 0,
                  ),
                  child: isLoading
                      ? const SizedBox(
                          height: 22,
                          width: 22,
                          child: CircularProgressIndicator(
                            color: Colors.white,
                            strokeWidth: 2.5,
                          ),
                        )
                      : Text(
                          cta,
                          style: h2.copyWith(color: Colors.white, fontSize: 16),
                        ),
                ),
              ),
              const SizedBox(height: 32),
            ],
          ),
        ),
        // Skip — only rendered on optional pages
        if (onSkip != null)
          Positioned(
            top: 4,
            right: 16,
            child: TextButton(
              onPressed: onSkip,
              child: Text(
                skipLabel ?? 'Skip',
                style: const TextStyle(
                  fontSize: 14,
                  color: Colors.black38,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
          ),
      ],
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Step 1 — username text field
// ─────────────────────────────────────────────────────────────────────────────

class _UsernameField extends StatelessWidget {
  const _UsernameField({
    required this.controller,
    required this.onSubmit,
    this.error,
  });
  final TextEditingController controller;
  final VoidCallback onSubmit;
  final String? error;

  @override
  Widget build(BuildContext context) {
    return TextField(
      controller: controller,
      autofocus: true,
      textInputAction: TextInputAction.done,
      onSubmitted: (_) => onSubmit(),
      autocorrect: false,
      enableSuggestions: false,
      style: const TextStyle(fontSize: 16),
      decoration: InputDecoration(
        filled: true,
        fillColor: const Color(0xFFF5F5F5),
        hintText: 'e.g. john_doe',
        hintStyle: const TextStyle(color: Colors.black26),
        prefixText: '@  ',
        prefixStyle: TextStyle(
          color: primary,
          fontWeight: FontWeight.w700,
          fontSize: 16,
        ),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide.none,
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: primary, width: 1.5),
        ),
        errorText: error,
        contentPadding: const EdgeInsets.symmetric(
          horizontal: 16,
          vertical: 18,
        ),
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Step 2 — display name text field
// ─────────────────────────────────────────────────────────────────────────────

class _NameField extends StatelessWidget {
  const _NameField({required this.controller, required this.onSubmit});
  final TextEditingController controller;
  final VoidCallback onSubmit;

  @override
  Widget build(BuildContext context) {
    return TextField(
      controller: controller,
      autofocus: true,
      textInputAction: TextInputAction.done,
      onSubmitted: (_) => onSubmit(),
      textCapitalization: TextCapitalization.words,
      style: const TextStyle(fontSize: 16),
      decoration: InputDecoration(
        filled: true,
        fillColor: const Color(0xFFF5F5F5),
        hintText: 'Your name',
        hintStyle: const TextStyle(color: Colors.black26),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide.none,
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: primary, width: 1.5),
        ),
        contentPadding: const EdgeInsets.symmetric(
          horizontal: 16,
          vertical: 18,
        ),
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Step 3 — food preferences grid (Netflix-style tappable cards)
// ─────────────────────────────────────────────────────────────────────────────

class _FoodGrid extends StatelessWidget {
  const _FoodGrid({required this.selected, required this.onToggle});
  final Set<String> selected;
  final ValueChanged<String> onToggle;

  @override
  Widget build(BuildContext context) {
    return GridView.builder(
      padding: EdgeInsets.zero,
      gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
        crossAxisCount: 3,
        mainAxisSpacing: 12,
        crossAxisSpacing: 12,
        childAspectRatio: 1.0,
      ),
      itemCount: _kFoodTags.length,
      itemBuilder: (_, i) {
        final tag = _kFoodTags[i];
        final isOn = selected.contains(tag.id);
        return GestureDetector(
          onTap: () => onToggle(tag.id),
          child: AnimatedContainer(
            duration: const Duration(milliseconds: 180),
            decoration: BoxDecoration(
              color: isOn
                  ? primary.withValues(alpha: 0.12)
                  : const Color(0xFFF5F5F5),
              borderRadius: BorderRadius.circular(16),
              border: Border.all(
                color: isOn ? primary : Colors.transparent,
                width: 2,
              ),
            ),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Text(tag.emoji, style: const TextStyle(fontSize: 30)),
                const SizedBox(height: 6),
                Text(
                  tag.label,
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w600,
                    color: isOn ? primary : Colors.black54,
                  ),
                  textAlign: TextAlign.center,
                ),
              ],
            ),
          ),
        );
      },
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Step 4 — goals list
// ─────────────────────────────────────────────────────────────────────────────

class _GoalList extends StatelessWidget {
  const _GoalList({required this.selectedId, required this.onSelect});
  final String? selectedId;
  final ValueChanged<String> onSelect;

  @override
  Widget build(BuildContext context) {
    return ListView.separated(
      padding: EdgeInsets.zero,
      itemCount: _kGoalOptions.length,
      separatorBuilder: (_, __) => const SizedBox(height: 12),
      itemBuilder: (_, i) {
        final goal = _kGoalOptions[i];
        final isOn = selectedId == goal.id;
        return GestureDetector(
          onTap: () => onSelect(goal.id),
          child: AnimatedContainer(
            duration: const Duration(milliseconds: 180),
            padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 16),
            decoration: BoxDecoration(
              color: isOn
                  ? primary.withValues(alpha: 0.10)
                  : const Color(0xFFF5F5F5),
              borderRadius: BorderRadius.circular(16),
              border: Border.all(
                color: isOn ? primary : Colors.transparent,
                width: 2,
              ),
            ),
            child: Row(
              children: [
                Text(goal.emoji, style: const TextStyle(fontSize: 26)),
                const SizedBox(width: 16),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        goal.label,
                        style: TextStyle(
                          fontSize: 15,
                          fontWeight: FontWeight.w700,
                          color: isOn ? primary : Colors.black87,
                        ),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        goal.sublabel,
                        style: const TextStyle(
                          fontSize: 12,
                          color: Colors.black45,
                        ),
                      ),
                    ],
                  ),
                ),
                AnimatedOpacity(
                  opacity: isOn ? 1 : 0,
                  duration: const Duration(milliseconds: 180),
                  child: Icon(
                    Icons.check_circle_rounded,
                    color: primary,
                    size: 22,
                  ),
                ),
              ],
            ),
          ),
        );
      },
    );
  }
}
