import 'package:flutter/material.dart';
import 'package:food_deals/screens/home_screen.dart';
import 'package:food_deals/services/api_service.dart';
import 'package:food_deals/theme/tokens.dart';
import 'package:food_deals/widgets/controls.dart';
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
            '3-30 characters: lowercase letters, numbers, underscores',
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
    final back = _currentPage == 0
        ? null
        : () => _animateToPage(_currentPage - 1);

    final content = Column(
      children: [
        _StepProgressBar(current: _currentPage, total: _totalPages),
        Expanded(
          child: PageView(
            controller: _pageController,
            physics: const NeverScrollableScrollPhysics(),
            onPageChanged: (i) => setState(() => _currentPage = i),
            children: [
              // ── Step 1: Username ─────────────────────────────────────
              _StepPage(
                title: 'Pick a username',
                subtitle: 'This is how friends will find and recognise you.',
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
              _StepPage(
                title: 'What should we call you?',
                subtitle:
                    'The name your friends will see. A first name is fine.',
                cta: 'Continue',
                onCta: () => _animateToPage(2),
                onBack: back,
                child: _NameField(
                  controller: _nameController,
                  onSubmit: () => _animateToPage(2),
                ),
              ),

              // ── Step 3: Food preferences ──────────────────────────────
              _StepPage(
                title: 'What food are you into?',
                subtitle:
                    "Pick anything that looks good. We'll surface those deals first.",
                cta: 'Continue',
                onCta: () => _animateToPage(3),
                onBack: back,
                onSkip: _finish,
                child: _FoodTagGrid(
                  selected: _selectedFoods,
                  onToggle: (id) => setState(
                    () => _selectedFoods.contains(id)
                        ? _selectedFoods.remove(id)
                        : _selectedFoods.add(id),
                  ),
                ),
              ),

              // ── Step 4: Goals ────────────────────────────────────────
              _StepPage(
                title: "What's your main goal?",
                subtitle:
                    'This sets your default ranking mode. Change it anytime.',
                cta: "Let's go",
                onCta: _finish,
                onBack: back,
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
    );

    if (!isWideLayout(context)) {
      return Scaffold(
        backgroundColor: AppColors.surface,
        body: SafeArea(child: content),
      );
    }

    // Desktop: the same wizard in a card, rather than four steps of a phone
    // form stretched across a monitor.
    return Scaffold(
      backgroundColor: AppColors.lilac,
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520, maxHeight: 700),
            child: Container(
              margin: const EdgeInsets.all(AppSpacing.xl),
              decoration: BoxDecoration(
                color: AppColors.surface,
                borderRadius: AppRadius.cardBorder,
                boxShadow: AppShadows.raised,
              ),
              child: content,
            ),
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
      padding: const EdgeInsets.fromLTRB(
        AppSpacing.xl,
        AppSpacing.xl,
        AppSpacing.xl,
        0,
      ),
      child: Row(
        children: List.generate(total, (i) {
          return Expanded(
            child: AnimatedContainer(
              duration: const Duration(milliseconds: 300),
              height: 6,
              margin: EdgeInsets.only(right: i < total - 1 ? 6 : 0),
              decoration: BoxDecoration(
                color: i <= current ? AppColors.coral : AppColors.chip,
                borderRadius: AppRadius.pill,
              ),
            ),
          );
        }),
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Shared step layout: title / subtitle / scrollable body / CTA / back / skip
// ─────────────────────────────────────────────────────────────────────────────

class _StepPage extends StatelessWidget {
  const _StepPage({
    required this.title,
    required this.subtitle,
    required this.child,
    required this.cta,
    required this.onCta,
    this.onBack,
    this.onSkip,
    this.isLoading = false,
  });

  final String title;
  final String subtitle;
  final Widget child;
  final String cta;
  final VoidCallback onCta;

  /// Null on the first step, which has nothing to go back to.
  final VoidCallback? onBack;

  /// Only on the steps that are genuinely optional. A username is required
  /// before a profile can be created, so the first two steps have no skip.
  final VoidCallback? onSkip;
  final bool isLoading;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xl),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const SizedBox(height: AppSpacing.xxl),
          Text(title, style: AppText.heading),
          const SizedBox(height: AppSpacing.sm),
          Text(
            subtitle,
            style: AppText.body.copyWith(
              color: AppColors.inkSecondary,
              height: 1.5,
            ),
          ),
          const SizedBox(height: AppSpacing.xl),
          Expanded(child: SingleChildScrollView(child: child)),
          const SizedBox(height: AppSpacing.lg),
          PillButton(label: cta, loading: isLoading, onPressed: onCta),
          if (onBack != null)
            TextButton(
              onPressed: isLoading ? null : onBack,
              child: Text(
                'Back',
                style: AppText.body.copyWith(
                  color: AppColors.inkTertiary,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
          if (onSkip != null)
            TextButton(
              onPressed: isLoading ? null : onSkip,
              child: Text(
                'Skip for now',
                style: AppText.caption.copyWith(color: AppColors.inkFaint),
              ),
            ),
          SizedBox(
            height: onBack == null && onSkip == null
                ? AppSpacing.xxl
                : AppSpacing.lg,
          ),
        ],
      ),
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
      style: AppText.body.copyWith(fontSize: 15, fontWeight: FontWeight.w500),
      decoration: InputDecoration(
        hintText: 'e.g. john_doe',
        prefixText: '@  ',
        prefixStyle: AppText.bodyStrong.copyWith(
          color: AppColors.coral,
          fontWeight: FontWeight.w700,
        ),
        errorText: error,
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
    return AppTextField(
      hint: 'Display name',
      controller: controller,
      onSubmitted: (_) => onSubmit(),
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Step 3 — food preferences
// ─────────────────────────────────────────────────────────────────────────────

/// Emoji-and-label chips that wrap.
///
/// Was a three-column grid of square tiles, which forced the longer labels to
/// a tiny type size to fit their box. Chips size to their own label instead.
class _FoodTagGrid extends StatelessWidget {
  const _FoodTagGrid({required this.selected, required this.onToggle});
  final Set<String> selected;
  final ValueChanged<String> onToggle;

  @override
  Widget build(BuildContext context) {
    return Wrap(
      spacing: AppSpacing.sm,
      runSpacing: AppSpacing.sm,
      children: [
        for (final tag in _kFoodTags)
          _FoodChip(
            tag: tag,
            isSelected: selected.contains(tag.id),
            onTap: () => onToggle(tag.id),
          ),
      ],
    );
  }
}

class _FoodChip extends StatelessWidget {
  const _FoodChip({
    required this.tag,
    required this.isSelected,
    required this.onTap,
  });

  final _FoodTag tag;
  final bool isSelected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: isSelected ? AppColors.coral : AppColors.chip,
      borderRadius: AppRadius.blockBorder,
      child: InkWell(
        onTap: onTap,
        borderRadius: AppRadius.blockBorder,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
          child: Text(
            '${tag.emoji} ${tag.label}',
            style: AppText.body.copyWith(
              color: isSelected ? Colors.white : AppColors.ink,
              fontWeight: FontWeight.w600,
            ),
          ),
        ),
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Step 4 — goals
// ─────────────────────────────────────────────────────────────────────────────

class _GoalList extends StatelessWidget {
  const _GoalList({required this.selectedId, required this.onSelect});
  final String? selectedId;
  final ValueChanged<String> onSelect;

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        for (final goal in _kGoalOptions) ...[
          if (goal != _kGoalOptions.first) const SizedBox(height: AppSpacing.md),
          _GoalCard(
            goal: goal,
            isSelected: selectedId == goal.id,
            onTap: () => onSelect(goal.id),
          ),
        ],
      ],
    );
  }
}

class _GoalCard extends StatelessWidget {
  const _GoalCard({
    required this.goal,
    required this.isSelected,
    required this.onTap,
  });

  final _GoalOption goal;
  final bool isSelected;
  final VoidCallback onTap;

  /// The coral wash behind a chosen goal.
  static const _selectedFill = Color(0xFFFFF5F2);

  @override
  Widget build(BuildContext context) {
    final fill = isSelected ? _selectedFill : AppColors.surface;

    return Material(
      color: fill,
      borderRadius: AppRadius.blockBorder,
      child: InkWell(
        onTap: onTap,
        borderRadius: AppRadius.blockBorder,
        child: Ink(
          decoration: BoxDecoration(
            color: fill,
            borderRadius: AppRadius.blockBorder,
            border: Border.all(
              color: isSelected ? AppColors.coral : AppColors.hairline,
              width: isSelected ? 2 : 1,
            ),
          ),
          padding: const EdgeInsets.all(AppSpacing.lg),
          child: Row(
            children: [
              Text(goal.emoji, style: const TextStyle(fontSize: 24)),
              const SizedBox(width: AppSpacing.lg),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(goal.label, style: AppText.bodyStrong),
                    const SizedBox(height: 2),
                    Text(goal.sublabel, style: AppText.caption),
                  ],
                ),
              ),
              if (isSelected) ...[
                const SizedBox(width: AppSpacing.sm),
                const Icon(Icons.check, size: 18, color: AppColors.coral),
              ],
            ],
          ),
        ),
      ),
    );
  }
}
