import 'dart:async';
import 'dart:math';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:sendoh_organizer/core/i18n.dart';
import 'package:sendoh_organizer/design/design.dart';
import 'package:sendoh_organizer/features/collections/coordination.dart'
    show coordinationMoney;
import 'package:sendoh_organizer/main.dart' show apiProvider;

/// How people give. Not every collection is a split.
enum GivingKind { anyAmount, same, custom, njangi }

/// Create a collection in four short steps: what it is for, how people give,
/// who is in it, and a review. Every amount shown comes from the server's
/// pricing, so what the organizer sees here is what contributors will see.
class CreateCollection extends ConsumerStatefulWidget {
  const CreateCollection({super.key});
  @override
  ConsumerState<CreateCollection> createState() => _CreateCollectionState();
}

class _CreateCollectionState extends ConsumerState<CreateCollection> {
  final form = GlobalKey<FormState>();
  final name = TextEditingController(),
      description = TextEditingController(),
      amount = TextEditingController(),
      participant = TextEditingController(),
      personAmount = TextEditingController();
  final List<String> people = [];

  /// Organizer sets each amount: what they want from each person, by index.
  final List<int> wants = [];

  /// The server's asks for [wants] (POST /pricing/preview, asked_many).
  Map<String, dynamic>? customPreview;
  GivingKind kind = GivingKind.anyAmount;

  /// Same for everyone: true when the organizer types the total they want,
  /// false when they type what each person gives.
  bool byTotal = true;
  bool membersSeeStatus = true;
  int headcount = 10;
  DateTime? deadline;
  int step = 0;
  bool busy = false, submitted = false;
  String? error;

  /// The server's numbers for the current choice (POST /pricing/preview).
  Map<String, dynamic>? preview;
  bool previewing = false, previewFailed = false;
  Timer? _debounce;
  int _previewSeq = 0;

  String key =
      List.generate(24, (_) => Random.secure().nextInt(16).toRadixString(16))
          .join();

  @override
  void dispose() {
    _debounce?.cancel();
    for (final c in [name, description, amount, participant, personAmount]) {
      c.dispose();
    }
    super.dispose();
  }

  int? get typedAmount {
    final n = int.tryParse(amount.text.trim());
    return n == null || n <= 0 ? null : n;
  }

  void changed() {
    if (submitted) {
      key = List.generate(
          24, (_) => Random.secure().nextInt(16).toRadixString(16)).join();
      submitted = false;
    }
  }

  // ---- Server pricing --------------------------------------------------

  void refreshPreview() {
    changed();
    _debounce?.cancel();
    final value = typedAmount;
    if (kind == GivingKind.anyAmount || value == null) {
      setState(() {
        preview = null;
        previewFailed = false;
      });
      return;
    }
    setState(() => previewing = true);
    _debounce = Timer(const Duration(milliseconds: 350), () => _fetch(value));
  }

  Future<void> _fetch(int value) async {
    final seq = ++_previewSeq;
    final split = kind == GivingKind.same && byTotal;
    try {
      final data = await ref.read(apiProvider).request('/pricing/preview',
          body: split
              ? {'kind': 'split', 'amount': value, 'people': headcount}
              : {'kind': 'asked', 'amount': value});
      if (!mounted || seq != _previewSeq) return;
      setState(() {
        preview = Map<String, dynamic>.from(data as Map);
        previewing = false;
        previewFailed = false;
      });
    } catch (_) {
      if (!mounted || seq != _previewSeq) return;
      setState(() {
        preview = null;
        previewing = false;
        previewFailed = true;
      });
    }
  }

  /// What each person is asked to pay, before fees.
  int? get share => preview == null
      ? null
      : (preview!['share'] ?? preview!['ask'] as num?)?.toInt();

  Map<String, dynamic>? get contribution => preview?['contribution'] is Map
      ? Map<String, dynamic>.from(preview!['contribution'] as Map)
      : null;

  bool get givingReady {
    if (kind == GivingKind.anyAmount || kind == GivingKind.custom) return true;
    return typedAmount != null && share != null && !previewing;
  }

  // ---- Save -------------------------------------------------------------

  Map<String, dynamic> payload() {
    final base = <String, dynamic>{
      'name': name.text.trim(),
      'description': description.text.trim(),
      'currency': 'XAF',
      'deadline_at': deadline == null
          ? null
          : DateTime.utc(deadline!.year, deadline!.month, deadline!.day, 22, 59)
              .toIso8601String(),
      'participants': people.map((n) => {'name': n}).toList(),
      'publish': true,
      'recurring': kind == GivingKind.njangi,
      'members_see_status': membersSeeStatus,
    };
    if (kind == GivingKind.custom) {
      final asks = (customPreview!['asks'] as List).cast<num>().map((n) => n.toInt()).toList();
      return {
        ...base,
        'participants': [
          for (var i = 0; i < people.length; i++)
            {'name': people[i], 'expected_amount': asks[i]}
        ],
        'mode': 'EXPECTED_TOTAL',
        // People who join by link later are asked the smallest amount.
        'expected_amount': asks.reduce(min),
        'target_amount': (customPreview!['total_asked'] as num).toInt(),
      };
    }
    if (kind == GivingKind.anyAmount) {
      return {
        ...base,
        'mode': 'ANY_AMOUNT',
        'expected_amount': null,
        'target_amount': typedAmount,
      };
    }
    final each = share!;
    final knownGroup = kind == GivingKind.njangi || byTotal;
    return {
      ...base,
      'mode': 'EXPECTED_TOTAL',
      'expected_amount': each,
      'target_amount': knownGroup ? each * headcount : null,
    };
  }

  Future<void> save() async {
    setState(() {
      busy = true;
      error = null;
      submitted = true;
    });
    try {
      final data = await ref
          .read(apiProvider)
          .request('/collections', key: key, body: payload());
      if (mounted) Navigator.of(context).pop(Map<String, dynamic>.from(data));
    } catch (e) {
      if (mounted) setState(() => error = '$e');
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  void addPerson() {
    final value = participant.text.trim();
    if (value.isEmpty) return;
    int? want;
    if (kind == GivingKind.custom) {
      want = int.tryParse(personAmount.text.trim());
      if (want == null || want <= 0) {
        setState(() => error = t('Enter how much {name} should give.', {'name': value}));
        return;
      }
    }
    if (people.length >= 200) {
      setState(() => error = t('You can add up to 200 people.'));
      return;
    }
    changed();
    setState(() {
      people.add(value);
      if (want != null) wants.add(want);
      customPreview = null;
      error = null;
      participant.clear();
      personAmount.clear();
    });
  }

  Future<bool> fetchCustom() async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final data = await ref.read(apiProvider).request('/pricing/preview',
          body: {'kind': 'asked_many', 'amounts': wants});
      if (!mounted) return false;
      setState(() => customPreview = Map<String, dynamic>.from(data as Map));
      return true;
    } catch (e) {
      if (mounted) setState(() => error = '$e');
      return false;
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> pickDeadline() async {
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    final d = await showDatePicker(
        context: context,
        initialDate:
            deadline != null && !deadline!.isBefore(today) ? deadline! : today,
        firstDate: today,
        lastDate: today.add(const Duration(days: 3650)));
    if (d != null) {
      changed();
      setState(() => deadline = d);
    }
  }

  Future<void> next() async {
    if (!form.currentState!.validate()) return;
    if (step == 1 && !givingReady) {
      if (previewFailed && typedAmount != null) _fetch(typedAmount!);
      return;
    }
    if (step == 2 && participant.text.trim().isNotEmpty) addPerson();
    if (step == 2 && kind == GivingKind.custom) {
      if (people.isEmpty) {
        setState(() => error = t('Add at least one person and their amount.'));
        return;
      }
      if (!await fetchCustom()) return;
    }
    if (step < 3) {
      setState(() => step++);
    } else {
      save();
    }
  }

  // ---- UI ---------------------------------------------------------------

  String get title => switch (step) {
        0 => t('What are you collecting for?'),
        1 => t('How should people give?'),
        2 => t('Who is in it?'),
        _ => t('Check and create'),
      };

  @override
  Widget build(BuildContext context) => PopScope(
        canPop: step == 0 && !busy,
        onPopInvokedWithResult: (didPop, _) {
          if (!didPop && step > 0 && !busy) setState(() => step--);
        },
        child: Scaffold(
          appBar: AppBar(
              title: Text(t('New collection')),
              leading: IconButton(
                  tooltip: t('Back'),
                  onPressed: busy
                      ? null
                      : () => step > 0
                          ? setState(() => step--)
                          : Navigator.pop(context),
                  icon: const Icon(Icons.arrow_back))),
          body: SafeArea(
            child: Form(
              key: form,
              child: Column(children: [
                _StepBar(step: step, count: 4),
                Expanded(
                  child: ListView(
                    padding: const EdgeInsets.fromLTRB(24, 20, 24, 24),
                    children: [
                      Text(title,
                          style: SendohTextStyles.headingMedium),
                      const SizedBox(height: 24),
                      ...switch (step) {
                        0 => purposeStep(),
                        1 => givingStep(),
                        2 => peopleStep(),
                        _ => reviewStep(),
                      },
                      if (error != null)
                        Padding(
                            padding: const EdgeInsets.only(top: 18),
                            child: Text(error!,
                                style:
                                    const TextStyle(color: SendohColors.red))),
                    ],
                  ),
                ),
                Padding(
                  padding: const EdgeInsets.fromLTRB(24, 8, 24, 16),
                  child: FilledButton(
                      onPressed: busy || (step == 1 && previewing) ? null : next,
                      child: Text(busy
                          ? t('Creating…')
                          : step == 3
                              ? t('Create collection')
                              : step == 1 && previewFailed
                                  ? t('Try again')
                                  : t('Continue'))),
                ),
              ]),
            ),
          ),
        ),
      );

  List<Widget> purposeStep() => [
        _Label(t('Name')),
        TextFormField(
            controller: name,
            onChanged: (_) => changed(),
            maxLength: 120,
            textCapitalization: TextCapitalization.sentences,
            decoration: InputDecoration(
                hintText: t('e.g. Kribi trip, August'), counterText: ''),
            validator: (v) =>
                v == null || v.trim().isEmpty ? t('Give it a name') : null),
        const SizedBox(height: 20),
        _Label(t('A few words for the group (optional)')),
        TextFormField(
            controller: description,
            onChanged: (_) => changed(),
            maxLength: 2000,
            maxLines: 2,
            decoration: InputDecoration(
                hintText: t('What is the money for?'), counterText: '')),
        const SizedBox(height: 20),
        _Label(t('Deadline (optional)')),
        OutlinedButton.icon(
            onPressed: pickDeadline,
            icon: const Icon(Icons.calendar_today_outlined, size: 18),
            label: Text(deadline == null
                ? t('Choose a date')
                : displayDate(DateTime.utc(
                        deadline!.year, deadline!.month, deadline!.day)
                    .toIso8601String()))),
        if (deadline != null)
          Align(
              alignment: Alignment.centerRight,
              child: TextButton(
                  onPressed: () {
                    changed();
                    setState(() => deadline = null);
                  },
                  child: Text(t('Remove deadline')))),
      ];

  List<Widget> givingStep() => [
        _KindTile(
            selected: kind == GivingKind.anyAmount,
            icon: Icons.volunteer_activism_outlined,
            title: t('Any amount'),
            subtitle: t('Funerals, gifts, church, birthdays'),
            onTap: () => choose(GivingKind.anyAmount)),
        _KindTile(
            selected: kind == GivingKind.same,
            icon: Icons.groups_outlined,
            title: t('Same amount for everyone'),
            subtitle: t('A trip, team kit, sharing a bill'),
            onTap: () => choose(GivingKind.same)),
        _KindTile(
            selected: kind == GivingKind.custom,
            icon: Icons.tune,
            title: t('A different amount for each person'),
            subtitle: t('Family where elders give more, orders'),
            onTap: () => choose(GivingKind.custom)),
        _KindTile(
            selected: kind == GivingKind.njangi,
            icon: Icons.autorenew,
            title: t('Njangi rounds'),
            subtitle: t('Everyone gives each round, one member receives'),
            onTap: () => choose(GivingKind.njangi)),
        const SizedBox(height: 20),
        ...switch (kind) {
          GivingKind.anyAmount => [
              _Label(t('Goal (optional)')),
              _AmountField(controller: amount, onChanged: refreshPreview),
              const SizedBox(height: 10),
              Text(
                  t('People give what they choose. When the money is sent to you, Mobile Money keeps 1%.'),
                  style: SendohTextStyles.caption),
            ],
          GivingKind.same => [
              _Label(byTotal
                  ? t('How much do you want to receive?')
                  : t('How much should each person give you?')),
              _AmountField(
                  controller: amount, onChanged: refreshPreview, required: true),
              if (byTotal) ...[
                const SizedBox(height: 16),
                _Headcount(
                    label: t('Split between'),
                    value: headcount,
                    onChanged: (v) {
                      setState(() => headcount = v);
                      refreshPreview();
                    }),
              ],
              Align(
                alignment: Alignment.centerLeft,
                child: TextButton(
                    onPressed: () {
                      setState(() => byTotal = !byTotal);
                      refreshPreview();
                    },
                    child: Text(byTotal
                        ? t('Set the amount per person instead')
                        : t('Set the total instead'))),
              ),
              _PricingSummary(
                  share: share,
                  contribution: contribution,
                  receives: byTotal ? typedAmount : null,
                  loading: previewing,
                  failed: previewFailed),
            ],
          GivingKind.custom => [
              Text(t('On the next step, add each person and how much you want from them.'),
                  style: SendohTextStyles.caption),
            ],
          GivingKind.njangi => [
              _Label(t('How much does each member give per round?')),
              _AmountField(
                  controller: amount, onChanged: refreshPreview, required: true),
              const SizedBox(height: 16),
              _Headcount(
                  label: t('Members'),
                  value: headcount,
                  onChanged: (v) {
                    setState(() => headcount = v);
                    refreshPreview();
                  }),
              _PricingSummary(
                  share: share,
                  contribution: contribution,
                  receives: typedAmount == null ? null : typedAmount! * headcount,
                  receivesLabel: t('Each round, the member receiving gets'),
                  loading: previewing,
                  failed: previewFailed),
            ],
        },
      ];

  void choose(GivingKind value) {
    if (kind == value) return;
    setState(() {
      kind = value;
      preview = null;
      previewFailed = false;
    });
    refreshPreview();
  }

  List<Widget> peopleStep() => [
        Text(
            kind == GivingKind.custom
                ? t('Add each person and how much you want to receive from them.')
                : t('Add names now, or just share the link after creating it.'),
            style: SendohTextStyles.caption),
        const SizedBox(height: 16),
        if (kind == GivingKind.custom) ...[
          TextField(
              controller: participant,
              maxLength: 120,
              textCapitalization: TextCapitalization.words,
              decoration: InputDecoration(hintText: t('Full name'), counterText: '')),
          const SizedBox(height: 8),
          Row(children: [
            Expanded(
                child: TextField(
                    controller: personAmount,
                    keyboardType: TextInputType.number,
                    inputFormatters: [
                      FilteringTextInputFormatter.digitsOnly,
                      LengthLimitingTextInputFormatter(10),
                    ],
                    onSubmitted: (_) => addPerson(),
                    decoration: InputDecoration(
                        hintText: t('Amount you want'), suffixText: 'FCFA'))),
            const SizedBox(width: 8),
            IconButton.filledTonal(
                tooltip: t('Add'),
                onPressed: addPerson,
                icon: const Icon(Icons.add)),
          ]),
        ] else
        TextField(
            controller: participant,
            maxLength: 120,
            textCapitalization: TextCapitalization.words,
            onSubmitted: (_) => addPerson(),
            decoration: InputDecoration(
                hintText: t('Full name'),
                counterText: '',
                suffixIcon: IconButton(
                    tooltip: t('Add'),
                    onPressed: addPerson,
                    icon: const Icon(Icons.add, color: SendohColors.teal)))),
        const SizedBox(height: 8),
        ...people.asMap().entries.map((e) => ListTile(
            contentPadding: EdgeInsets.zero,
            leading: PersonAvatar(e.value, radius: 18),
            title: Text(e.value, style: SendohTextStyles.bodyMedium),
            subtitle: kind == GivingKind.custom && e.key < wants.length
                ? Text(coordinationMoney(wants[e.key]),
                    style: SendohTextStyles.caption)
                : null,
            trailing: IconButton(
                tooltip: t('Remove {value}', {'value': e.value}),
                icon: const Icon(Icons.close, size: 19),
                onPressed: () {
                  changed();
                  setState(() {
                    people.removeAt(e.key);
                    if (e.key < wants.length) wants.removeAt(e.key);
                    customPreview = null;
                  });
                }))),
        if (people.isNotEmpty)
          Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(
                  people.length == 1
                      ? t('1 person added')
                      : t('{count} people added', {'count': people.length}),
                  style: SendohTextStyles.caption)),
      ];

  List<Widget> reviewStep() {
    final each = share;
    final c = contribution;
    return [
      SurfaceCard(
        child:
            Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text(name.text.trim(), style: SendohTextStyles.titleSmall),
          if (description.text.trim().isNotEmpty) ...[
            const SizedBox(height: 6),
            Text(description.text.trim(), style: SendohTextStyles.caption),
          ],
          const Divider(),
          SummaryRow(
              t('How people give'),
              switch (kind) {
                GivingKind.anyAmount => t('Any amount'),
                GivingKind.same => t('Same amount for everyone'),
                GivingKind.custom => t('A different amount for each person'),
                GivingKind.njangi => t('Njangi rounds'),
              }),
          if (kind == GivingKind.custom && customPreview != null) ...[
            for (var i = 0; i < people.length; i++)
              SummaryRow(people[i],
                  coordinationMoney((customPreview!['asks'] as List)[i])),
            SummaryRow(t('You receive at least'),
                coordinationMoney(wants.fold<int>(0, (a, b) => a + b)),
                bold: true),
            SummaryRow(t('People who join by link pay'),
                coordinationMoney((customPreview!['asks'] as List)
                    .cast<num>()
                    .reduce(min))),
          ],
          if (kind == GivingKind.anyAmount)
            SummaryRow(t('Goal'),
                typedAmount == null ? t('No goal') : coordinationMoney(typedAmount)),
          if (each != null)
            SummaryRow(t('Each person pays'), coordinationMoney(each)),
          if (c != null)
            SummaryRow(t('Plus fees, paid by each person'),
                coordinationMoney(c['fees'])),
          if (kind == GivingKind.same && byTotal && typedAmount != null)
            SummaryRow(t('You receive at least'), coordinationMoney(typedAmount),
                bold: true),
          SummaryRow(
              t('Deadline'),
              deadline == null
                  ? t('No deadline')
                  : displayDate(DateTime.utc(
                          deadline!.year, deadline!.month, deadline!.day)
                      .toIso8601String())),
          SummaryRow(t('People added'), '${people.length}'),
        ]),
      ),
      const SizedBox(height: 8),
      SwitchListTile(
          contentPadding: EdgeInsets.zero,
          value: membersSeeStatus,
          onChanged: (v) => setState(() => membersSeeStatus = v),
          title: Text(t('Members see who has paid'),
              style: const TextStyle(fontSize: 14)),
          subtitle: Text(t('Names and paid or not yet. Amounts stay private.'),
              style: const TextStyle(fontSize: 12))),
      const SizedBox(height: 8),
      Text(t('Creating a collection is free. Anyone with the link can join.'),
          style: SendohTextStyles.caption),
    ];
  }
}

// ---- Pieces ---------------------------------------------------------------

class _StepBar extends StatelessWidget {
  const _StepBar({required this.step, required this.count});
  final int step, count;
  @override
  Widget build(BuildContext context) => Semantics(
        label: t('Step {value} of {count}', {'value': step + 1, 'count': count}),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(24, 4, 24, 0),
          child: Row(
              children: List.generate(
                  count,
                  (i) => Expanded(
                      child: AnimatedContainer(
                          duration: const Duration(milliseconds: 220),
                          height: 4,
                          margin: EdgeInsets.only(right: i == count - 1 ? 0 : 6),
                          decoration: BoxDecoration(
                              color: i <= step
                                  ? SendohColors.orange
                                  : SendohColors.border,
                              borderRadius: BorderRadius.circular(4)))))),
        ),
      );
}

class _Label extends StatelessWidget {
  const _Label(this.text);
  final String text;
  @override
  Widget build(BuildContext context) => Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Text(text,
          style: const TextStyle(fontSize: 13, color: SendohColors.secondary)));
}

class _AmountField extends StatelessWidget {
  const _AmountField(
      {required this.controller, required this.onChanged, this.required = false});
  // Optional amounts show no placeholder number; "0" reads like a value.
  final TextEditingController controller;
  final VoidCallback onChanged;
  final bool required;
  @override
  Widget build(BuildContext context) => TextFormField(
      controller: controller,
      onChanged: (_) => onChanged(),
      keyboardType: TextInputType.number,
      inputFormatters: [
        FilteringTextInputFormatter.digitsOnly,
        LengthLimitingTextInputFormatter(10),
      ],
      style: const TextStyle(
          fontSize: 22,
          fontWeight: FontWeight.w600,
          fontFeatures: [FontFeature.tabularFigures()]),
      decoration: InputDecoration(
          hintText: required ? '0' : null, suffixText: 'FCFA'),
      validator: (v) {
        final n = int.tryParse((v ?? '').trim());
        if ((v ?? '').trim().isEmpty) return required ? t('Enter an amount') : null;
        return n == null || n <= 0 ? t('Enter an amount in FCFA') : null;
      });
}

class _KindTile extends StatelessWidget {
  const _KindTile(
      {required this.selected,
      required this.icon,
      required this.title,
      required this.subtitle,
      required this.onTap});
  final bool selected;
  final IconData icon;
  final String title, subtitle;
  final VoidCallback onTap;
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(bottom: 10),
        child: Semantics(
          selected: selected,
          button: true,
          child: Material(
            color: selected ? SendohColors.tealSoft : SendohColors.surface,
            shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(14),
                side: BorderSide(
                    color: selected ? SendohColors.teal : SendohColors.border,
                    width: selected ? 1.4 : .8)),
            child: InkWell(
              borderRadius: BorderRadius.circular(14),
              onTap: () {
                HapticFeedback.selectionClick();
                onTap();
              },
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Row(children: [
                  Icon(icon, color: SendohColors.teal),
                  const SizedBox(width: 14),
                  Expanded(
                      child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                        Text(title, style: SendohTextStyles.titleSmall),
                        const SizedBox(height: 2),
                        Text(subtitle, style: SendohTextStyles.caption),
                      ])),
                  Icon(
                      selected
                          ? Icons.radio_button_checked
                          : Icons.radio_button_unchecked,
                      color: selected ? SendohColors.teal : SendohColors.muted),
                ]),
              ),
            ),
          ),
        ),
      );
}

class _Headcount extends StatelessWidget {
  const _Headcount(
      {required this.label, required this.value, required this.onChanged});
  final String label;
  final int value;
  final ValueChanged<int> onChanged;
  @override
  Widget build(BuildContext context) => Row(children: [
        Expanded(child: Text(label, style: SendohTextStyles.bodyMedium)),
        IconButton(
            tooltip: t('Fewer people'),
            onPressed: value > 2 ? () => onChanged(value - 1) : null,
            icon: const Icon(Icons.remove)),
        SizedBox(
            width: 96,
            child: Text(
                value == 1
                    ? t('1 person')
                    : t('{count} people', {'count': value}),
                textAlign: TextAlign.center,
                style: SendohTextStyles.titleSmall)),
        IconButton(
            tooltip: t('More people'),
            onPressed: value < 500 ? () => onChanged(value + 1) : null,
            icon: const Icon(Icons.add)),
      ]);
}

/// What each person pays and what the organizer receives, from the server.
/// Fees stay one tap away so the main numbers stay the focus.
class _PricingSummary extends StatefulWidget {
  const _PricingSummary(
      {required this.share,
      required this.contribution,
      required this.receives,
      required this.loading,
      required this.failed,
      this.receivesLabel});
  final int? share, receives;
  final Map<String, dynamic>? contribution;
  final bool loading, failed;
  final String? receivesLabel;
  @override
  State<_PricingSummary> createState() => _PricingSummaryState();
}

class _PricingSummaryState extends State<_PricingSummary> {
  bool open = false;
  @override
  Widget build(BuildContext context) {
    if (widget.failed) {
      return Padding(
          padding: const EdgeInsets.only(top: 12),
          child: Text(
              t('We couldn’t work out the amounts. Check your connection and try again.'),
              style: SendohTextStyles.caption));
    }
    if (widget.share == null) {
      return widget.loading
          ? const Padding(
              padding: EdgeInsets.only(top: 16),
              child: LinearProgressIndicator(color: SendohColors.teal))
          : const SizedBox.shrink();
    }
    final c = widget.contribution;
    return AnimatedOpacity(
      duration: const Duration(milliseconds: 180),
      opacity: widget.loading ? .5 : 1,
      child: Padding(
        padding: const EdgeInsets.only(top: 12),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          const Divider(height: 1),
          SummaryRow(t('Each person’s share'), coordinationMoney(widget.share)),
          if (widget.receives != null)
            SummaryRow(widget.receivesLabel ?? t('You receive at least'),
                coordinationMoney(widget.receives),
                bold: true),
          if (c != null) ...[
            InkWell(
              onTap: () => setState(() => open = !open),
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: 8),
                child: Row(children: [
                  Text(t('Fee details'),
                      style: const TextStyle(
                          fontSize: 13,
                          color: SendohColors.teal,
                          fontWeight: FontWeight.w600)),
                  Icon(open ? Icons.expand_less : Icons.chevron_right,
                      size: 18, color: SendohColors.teal),
                ]),
              ),
            ),
            AnimatedSize(
              duration: const Duration(milliseconds: 200),
              child: open
                  ? Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                                t('Each person pays their share plus {fees} in fees: Mobile Money {momo} and Sendoh {sendoh}.',
                                    {
                                      'fees': coordinationMoney(c['fees']),
                                      'momo': coordinationMoney(c['collection_fee']),
                                      'sendoh': coordinationMoney(c['sendoh_fee']),
                                    }),
                                style: SendohTextStyles.caption),
                            const SizedBox(height: 6),
                            Text(
                                t('The share includes about 1% so that, after Mobile Money’s fee for sending it to you, you still get the full amount.'),
                                style: SendohTextStyles.caption),
                          ]))
                  : const SizedBox(width: double.infinity),
            ),
          ],
        ]),
      ),
    );
  }
}
