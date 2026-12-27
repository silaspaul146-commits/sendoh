import 'package:sendoh_organizer/core/secure_screen.dart';
import 'package:sendoh_organizer/core/device_lock.dart';
import 'package:sendoh_organizer/core/i18n.dart';
import 'package:sendoh_organizer/features/account/money_numbers.dart';
import 'package:sendoh_organizer/core/config.dart';
import 'dart:math';
import 'dart:async';
import 'dart:convert';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter/material.dart';
import 'package:sendoh_organizer/core/api.dart';
import 'package:sendoh_organizer/design/design.dart';
import 'package:sendoh_organizer/features/collections/coordination.dart'
    show coordinationMoney, MemberPosition;

String paymentKey() => List.generate(24,
        (_) => Random.secure().nextInt(256).toRadixString(16).padLeft(2, '0'))
    .join();

/// Provider-backed contributions using the existing checkout layout.
class ContributionCheckout extends StatefulWidget {
  const ContributionCheckout(
      {super.key,
      required this.api,
      required this.collectionId,
      required this.collection,
      required this.name,
      this.expected,
      this.existing});
  final SendohApi api;
  final String collectionId, collection, name;
  final int? expected;
  final Map<String, dynamic>? existing;
  @override
  State<ContributionCheckout> createState() => _ContributionCheckoutState();
}

class _ContributionCheckoutState extends State<ContributionCheckout>
    with SecureWindow<ContributionCheckout> {
  late final amount =
      TextEditingController(text: widget.expected?.toString() ?? '');
  final note = TextEditingController();
  Map<String, dynamic>? payment;
  Map<String, dynamic>? submission;

  /// The backend's review terms. A quote creates nothing and charges nothing.
  Map<String, dynamic>? quote;

  /// Where the payer's own share stands after a verified contribution.
  String? standing;
  String requestKey = paymentKey(), method = 'MTN';
  String? error, storageKey;
  Timer? poll;
  final phone = TextEditingController();
  final storage = const FlutterSecureStorage();
  bool ready = false;
  bool busy = false, confirmed = false;
  int step = 0;

  @override
  void initState() {
    super.initState();
    payment = widget.existing;
    restore();
    if (payment != null) {
      amount.text = '${payment!['amount']}';
      note.text = payment!['note'] as String? ?? '';
      method = payment!['method'] as String;
      step = payment!['status'] == 'PENDING' ? 3 : 4;
    }
  }

  @override
  void dispose() {
    poll?.cancel();
    phone.dispose();
    amount.dispose();
    note.dispose();
    super.dispose();
  }

  Duration pollDelay = const Duration(seconds: 5);

  /// Quiet background checks with backoff: no busy bar, no disabled buttons.
  /// "Refresh payment status" remains the explicit, visible check.
  void schedule() {
    poll?.cancel();
    if (payment?['status'] == 'SUCCEEDED' && standing == null) {
      loadStanding();
    }
    if (mounted && payment?['status'] == 'PENDING') {
      poll = Timer(pollDelay, () async {
        await quietCheck();
        final next = pollDelay.inSeconds * 2;
        pollDelay = Duration(seconds: next > 60 ? 60 : next);
        schedule();
      });
    }
  }

  Future<void> quietCheck() async {
    if (busy || payment == null || !mounted) {
      return;
    }
    try {
      final result = await widget.api.request(
          '/provider-payments/${payment!['id']}/refresh',
          body: <String, dynamic>{});
      if (mounted && !busy) {
        setState(() {
          payment = Map<String, dynamic>.from(result);
          if (payment!['status'] != 'PENDING') {
            step = 4;
          }
        });
        if (payment!['status'] == 'SUCCEEDED') {
          loadStanding();
        }
      }
    } catch (_) {
      // The next check, or the explicit refresh, retries.
    }
  }

  Future<void> restore() async {
    await run(() async {
      final me = await widget.api.request('/me');
      storageKey =
          'sendoh-payment:${widget.api.baseUrl}:${me['id']}:${widget.collectionId}';
      if (payment == null) {
        final saved = await storage.read(key: storageKey!);
        if (saved != null) {
          final draft = jsonDecode(saved) as Map<String, dynamic>;
          requestKey = draft['key'] as String;
          submission = Map<String, dynamic>.from(draft['body']);
          amount.text = '${submission!['amount']}';
          method = submission!['method'] as String;
          phone.text = submission!['payer_phone'] as String;
          step = 2;
          try {
            quote = await fetchQuote();
          } catch (_) {
            // Recovery still works without the review terms.
          }
          if (draft['id'] != null) {
            payment = Map<String, dynamic>.from(
                await widget.api.request('/provider-payments/${draft['id']}'));
            step = payment!['status'] == 'PENDING' ? 3 : 4;
          }
        }
        final history = await widget.api.request(
            '/me/provider-payments?payer_only=true&collection_id=${Uri.encodeQueryComponent(widget.collectionId)}');
        final pending =
            (history['items'] as List).where((p) => p['status'] == 'PENDING');
        if (pending.isNotEmpty && payment == null) {
          payment = Map<String, dynamic>.from(pending.first);
          step = 3;
        }
      }
      if (mounted) {
        setState(() => ready = true);
      }
    });
    schedule();
  }

  Future<void> run(Future<void> Function() action) async {
    if (busy) {
      return;
    }
    setState(() {
      busy = true;
      error = null;
    });
    try {
      await action();
    } catch (e) {
      if (mounted) {
        setState(() => error = '$e');
      }
    } finally {
      if (mounted) {
        setState(() => busy = false);
      }
    }
  }

  Future<Map<String, dynamic>> fetchQuote() async => Map<String, dynamic>.from(
      await widget.api.request('/provider-payments/quote',
          body: submission ??
              {
                'collection_id': widget.collectionId,
                'amount': int.parse(amount.text),
                'method': method,
                'payer_phone': phone.text.trim()
              }));

  Future<void> reviewQuote() => run(() async {
        if (!RegExp(r'^(?:\+237)?6[0-9]{8}$').hasMatch(phone.text.trim())) {
          throw FormatException(t('Enter a valid Mobile Money number.'));
        }
        final q = await fetchQuote();
        if (mounted) {
          setState(() {
            quote = q;
            step = 2;
          });
        }
      });

  /// Read the member's own position from the server after confirmation.
  Future<void> loadStanding() async {
    try {
      final joined = await widget.api.request('/me/joined-collections');
      final item = (joined as List)
          .map((j) => Map<String, dynamic>.from(j))
          .where((j) => j['collection_id'] == widget.collectionId)
          .firstOrNull;
      if (item != null && mounted) {
        setState(() => standing =
            MemberPosition.fromJoined(item).personalLine(coordinationMoney));
      }
    } catch (_) {
      // The collection screen shows it on return.
    }
  }

  void review() {
    final n = int.tryParse(amount.text);
    if (n == null || n <= 0 || n > 1000000000) {
      setState(() => error = t('Enter a positive whole FCFA amount.'));
      return;
    }
    setState(() {
      error = null;
      step = 1;
    });
  }

  Future<void> create() => run(() async {
        if (!ready || storageKey == null) {
          return;
        }
        if (!RegExp(r'^(?:\+237)?6[0-9]{8}$').hasMatch(phone.text.trim())) {
          throw FormatException(t('Enter a valid Mobile Money number.'));
        }
        // A new payment needs the owner's fingerprint or PIN; a retry of the
        // same one doesn't ask again.
        if (submission == null &&
            !await confirmWithDevice(t('Confirm your payment'))) {
          return;
        }
        submission ??= {
          'collection_id': widget.collectionId,
          'amount': int.parse(amount.text),
          'method': method,
          'payer_phone': phone.text.trim()
        };
        await storage.write(
            key: storageKey!,
            value: jsonEncode({'key': requestKey, 'body': submission}));
        final Map result;
        try {
          result = await widget.api
              .request('/provider-payments', body: submission, key: requestKey);
        } on ApiException catch (e) {
          // A clear refusal (a limit, a pause, a closed collection) means nothing
          // was created: forget the saved attempt so the next try starts fresh.
          if (e.status >= 400 && e.status < 500 && e.status != 408) {
            await storage.delete(key: storageKey!);
            submission = null;
            requestKey = paymentKey();
          }
          rethrow;
        }
        await storage.write(
            key: storageKey!,
            value: jsonEncode(
                {'key': requestKey, 'body': submission, 'id': result['id']}));
        if (mounted) {
          setState(() {
            payment = Map<String, dynamic>.from(result);
            step = payment!['status'] == 'PENDING' ? 3 : 4;
          });
          // Approval happens on the Mobile Money phone; Sendoh confirms in the
          // background and notifies. Nothing to wait for here.
          if (payment!['status'] == 'PENDING') {
            finishToHome(context,
                icon: Icons.phonelink_ring_outlined,
                title: t('Approve on your phone'),
                body: t(
                    'Approve {amount} in the Mobile Money prompt. We’ll let you know when it’s confirmed.',
                    {
                      'amount': coordinationMoney(
                          payment!['charged_amount'] ?? quote?['total'])
                    }));
          }
        }
      });

  Future<void> reload({bool receipt = false}) => run(() async {
        final result = await widget.api.request(
            '/provider-payments/${payment!['id']}/refresh',
            body: <String, dynamic>{});
        if (mounted) {
          setState(() {
            payment = Map<String, dynamic>.from(result);
            if (payment!['status'] != 'PENDING') {
              poll?.cancel();
            }
            step = payment!['status'] == 'PENDING'
                ? 3
                : receipt && payment!['status'] == 'SUCCEEDED'
                    ? 5
                    : 4;
          });
          if (payment!['status'] == 'SUCCEEDED' && standing == null) {
            loadStanding();
          }
        }
      });

  Future<void> restart() => run(() async {
        if (storageKey != null) {
          await storage.delete(key: storageKey!);
        }
        if (!mounted) {
          return;
        }
        setState(() {
          requestKey = paymentKey();
          payment = null;
          submission = null;
          poll?.cancel();
          confirmed = false;
          error = null;
          step = 0;
        });
      });

  @override
  Widget build(BuildContext context) {
    final success = payment?['status'] == 'SUCCEEDED';
    final awaiting = payment?['phase'] == 'AWAITING_APPROVAL';
    return Scaffold(
      appBar: AppBar(
          title: Text([
            // Each title names what the step asks of you.
            t('Contribute'),
            t('Pay with'),
            t('Review and approve'),
            t('Payment status'),
            success ? t('Paid') : t('Payment status'),
            t('Receipt')
          ][step]),
          actions: [if (!SendohConfig.paymentsLive) const TestPill()]),
      body: ListView(
          padding: const EdgeInsets.fromLTRB(24, 8, 24, 24),
          children: [
            if (step < 3) ...[
              // Three short steps; the bar is enough, no "Step x of y" to read.
              ClipRRect(
                  borderRadius: BorderRadius.circular(4),
                  child: LinearProgressIndicator(
                      minHeight: 4,
                      value: (step + 1) / 3,
                      color: SendohColors.teal,
                      backgroundColor: SendohColors.tealSoft)),
              const SizedBox(height: 20),
              Text(payment?['collection_name'] ?? widget.collection,
                  style: SendohTextStyles.caption),
              const SizedBox(height: 16),
            ],
            if (busy && step < 3) const LinearProgressIndicator(),
            if (!ready && !busy)
              TextButton(onPressed: restore, child: Text(t('Reconnect'))),
            if (error != null)
              Padding(
                  padding: const EdgeInsets.symmetric(vertical: 12),
                  child: Text(error!,
                      style: const TextStyle(color: SendohColors.red))),
            if (step == 0) ...[
              Text(t('How much are you giving?'),
                  style: SendohTextStyles.headingMedium),
              const SizedBox(height: 16),
              TextField(
                  controller: amount,
                  enabled: !busy,
                  keyboardType: TextInputType.number,
                  style: SendohTextStyles.displayLarge,
                  decoration: InputDecoration(
                      suffixText: 'FCFA',
                      helperText: (widget.expected ?? 0) > 0
                          ? t('Your share is {amount}',
                              {'amount': coordinationMoney(widget.expected)})
                          : t('You’ll see the fees before you approve.'))),
              const SizedBox(height: 12),
              // Quick amounts only when it's open.
              if ((widget.expected ?? 0) <= 0)
                Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: const <int>[500, 1000, 2000, 5000]
                        .map((value) => ActionChip(
                            label: Text(coordinationMoney(value)),
                            onPressed: busy
                                ? null
                                : () => setState(() => amount.text = '$value')))
                        .toList()),
              const SizedBox(height: 24),
              FilledButton(
                  onPressed: busy || !ready ? null : review,
                  child: Text(t('Continue'))),
            ],
            if (step == 1) ...[
              Text(t('Pay with'), style: SendohTextStyles.headingMedium),
              const SizedBox(height: 16),
              if (submission == null)
                // Pick a verified number; typing one is the exception.
                PayWithPicker(
                    api: widget.api,
                    enabled: !busy,
                    onChanged: (id, number, network) => setState(() {
                          phone.text = number;
                          if (network != null) method = network;
                        }))
              else
                Text('${methodLabel(method)} · ${phone.text}',
                    style: SendohTextStyles.bodyMedium),
              const SizedBox(height: 24),
              FilledButton(
                  onPressed: busy || !ready ? null : reviewQuote,
                  child: Text(t('Review contribution'))),
            ],
            if (step == 2) ...[
              if (quote != null) ...[
                // What I approve, big; then where it comes from.
                Center(
                    child: Column(children: [
                  Text(t('Total to approve'), style: SendohTextStyles.caption),
                  const SizedBox(height: 6),
                  Semantics(
                      liveRegion: true,
                      child: FittedBox(
                          fit: BoxFit.scaleDown,
                          child: Text(coordinationMoney(quote!['total']),
                              style: SendohTextStyles.displayLarge.copyWith(
                                  fontSize: 34,
                                  fontFeatures: const [
                                    FontFeature.tabularFigures()
                                  ])))),
                  const SizedBox(height: 4),
                  Text(
                      t('For {organizer}',
                          {'organizer': quote!['credited_to']['organizer']}),
                      style: SendohTextStyles.caption),
                ])),
                const SizedBox(height: 24),
                SurfaceCard(
                    child: Column(children: [
                  SummaryRow(t('Your share'),
                      coordinationMoney(quote!['contribution'])),
                  ..._feeRows(quote!['fees'], quote!['payer_fees']),
                  const Divider(height: 20),
                  SummaryRow(t('Pay with'),
                      '${quote!['method'] == 'MTN' ? 'MTN MoMo' : 'Orange Money'} ${quote!['payer_masked']}',
                      bold: true),
                ])),
              ] else
                Text(t('Getting your payment details…')),
              const SizedBox(height: 24),
              FilledButton(
                  onPressed:
                      busy || !ready || (quote == null && submission == null)
                          ? null
                          : () async {
                              await create();
                              schedule();
                            },
                  child: Text(busy
                      ? t('Saving payment…')
                      : submission != null
                          ? t('Recover contribution')
                          : t('Approve {amount}',
                              {'amount': coordinationMoney(quote?['total'])}))),
            ],
            if (step == 3) ...[
              const SizedBox(height: 24),
              // The backend decides between approval and confirmation; never "failed" on a timeout.
              StatusHero(
                  icon: awaiting
                      ? Icons.phonelink_ring_outlined
                      : Icons.hourglass_top_rounded,
                  title: awaiting
                      ? t('Approve on your phone')
                      : t('Confirming your payment'),
                  body: awaiting
                      ? t('Check your phone for the Mobile Money prompt.')
                      : t('Please don’t pay again.')),
              const SizedBox(height: 12),
              // It updates by itself; no button to press.
              Text(
                  '${coordinationMoney(payment!['charged_amount'] ?? payment!['amount'])} · ${payment!['method'] == 'MTN' ? 'MTN MoMo' : 'Orange Money'}',
                  textAlign: TextAlign.center,
                  style: SendohTextStyles.caption),
            ],
            if (step == 4) ...[
              const SizedBox(height: 24),
              StatusHero(
                  icon: success ? Icons.check_rounded : Icons.info_outline,
                  tone: success ? SendohColors.teal : SendohColors.secondary,
                  title:
                      success ? t('Paid. Thank you!') : t('Didn’t go through'),
                  body: success
                      ? (standing ??
                          t('Your contribution counts toward {collection_name}.', {
                            'collection_name':
                                payment?['collection_name'] ?? widget.collection
                          }))
                      : t('Nothing was added to the collection. You can try again.')),
              const SizedBox(height: 28),
              FilledButton(
                  onPressed: busy
                      ? null
                      : success
                          ? () => reload(receipt: true)
                          : restart,
                  child: Text(success ? t('View receipt') : t('Try again'))),
            ],
            if (step == 5) ...[
              SurfaceCard(
                  child: Column(children: [
                ..._amountRows(payment!),
                const Divider(height: 20),
                SummaryRow(
                    t('Method'),
                    payment!['method'] == 'MTN'
                        ? t('MTN Mobile Money')
                        : t('Orange Money')),
                SummaryRow(
                    t('Recorded'),
                    displayDate(DateTime.fromMillisecondsSinceEpoch(
                        ((payment!['updated_at'] ?? payment!['completed_at'])
                                as int) *
                            1000))),
                if ((payment!['note'] as String? ?? '').isNotEmpty)
                  SummaryRow(t('Note'), payment!['note']),
                SummaryRow(t('Reference'), '${payment!['reference']}'),
              ])),
              if (!SendohConfig.paymentsLive)
                Padding(
                    padding: const EdgeInsets.only(top: 12),
                    child: Text(
                        t('Test payment · not proof of a real payment.'),
                        textAlign: TextAlign.center,
                        style: SendohTextStyles.caption)),
            ],
            if (step >= 3) ...[
              const SizedBox(height: 12),
              OutlinedButton(
                  onPressed: busy ? null : () => Navigator.pop(context),
                  child: Text(t('View collection'))),
            ],
            // After paying, one gentle invitation, below everything you need.
            if (step == 4 && success) const _StartYourOwn(),
            if (step > 0 && step < 3 && submission == null)
              Center(
                  child: TextButton(
                      onPressed: busy ? null : () => setState(() => step--),
                      child: Text(t('Back')))),
          ]),
    );
  }
}

/// The payer's fees, line by line. Older collections took the Mobile Money fee
/// from the pot; that's said once, behind an (i), not as a paragraph.
List<Widget> _feeRows(Object? fees, Object? payerFees) {
  if (fees is Map) {
    return [
      SummaryRow(
          t('Mobile Money fee'), coordinationMoney(fees['mobile_money'])),
      SummaryRow(t('Sendoh fee'), coordinationMoney(fees['sendoh'])),
    ];
  }
  return [
    Row(children: [
      Expanded(child: Text(t('Fees'), style: SendohTextStyles.bodyMedium)),
      InfoButton(t('Fees'),
          t('This collection was set up before fees were added on top. The Mobile Money fee comes out of the collection, so you pay only your share.')),
      Text(t('From the collection'), style: SendohTextStyles.bodyMedium),
    ]),
  ];
}

class ContributionHistory extends StatefulWidget {
  const ContributionHistory(
      {super.key,
      required this.api,
      required this.collectionId,
      this.organizer = false});
  final SendohApi api;
  final String collectionId;
  final bool organizer;
  @override
  State<ContributionHistory> createState() => _ContributionHistoryState();
}

class _ContributionHistoryState extends State<ContributionHistory> {
  List<dynamic> rows = [];
  String? error, cursor;
  bool busy = false;
  @override
  void initState() {
    super.initState();
    load();
  }

  Future<void> load({bool more = false}) async {
    if (busy) {
      return;
    }
    setState(() {
      busy = true;
      error = null;
    });
    try {
      // Server-filtered to this collection. Organizers see contributions to it;
      // members see only their own.
      final query = StringBuffer(
          '/me/provider-payments?collection_id=${Uri.encodeQueryComponent(widget.collectionId)}');
      if (!widget.organizer) {
        query.write('&payer_only=true');
      }
      if (more && cursor != null) {
        query.write('&before=${Uri.encodeQueryComponent(cursor!)}');
      }
      final data = await widget.api.request(query.toString());
      final items = data['items'] as List;
      if (mounted) {
        setState(() {
          rows = more ? [...rows, ...items] : List<dynamic>.from(items);
          cursor = data['next_cursor'];
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() => error = t('Couldn’t load contributions. Try again.'));
      }
    } finally {
      if (mounted) {
        setState(() => busy = false);
      }
    }
  }

  Future<void> open(Map<String, dynamic> p) async {
    if (widget.organizer) {
      await showDialog<void>(
          context: context,
          builder: (context) => AlertDialog(
                  title: Text(contributionTitle(p)),
                  content: SingleChildScrollView(
                      child: Column(
                          mainAxisSize: MainAxisSize.min,
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                        SummaryRow(
                            t('Status'), contributionStatusLabel(p['status'])),
                        SummaryRow(t('Method'), methodLabel(p['method'])),
                        SummaryRow(t('Reference'), p['reference']),
                        const SizedBox(height: 8),
                        Text(t('Sandbox record · no real money moved.'),
                            style: TextStyle(
                                fontSize: 12, color: SendohColors.secondary)),
                      ])),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(context),
                        child: Text(t('Close')))
                  ]));
    } else {
      await Navigator.of(context).push(MaterialPageRoute<void>(
          builder: (_) => ContributionCheckout(
              api: widget.api,
              collectionId: widget.collectionId,
              collection: p['collection_name'] ?? t('Collection'),
              name: p['payer_name'] ?? t('your verified profile'),
              existing: p)));
    }
    if (mounted) {
      await load();
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: Text(t('Contributions')), actions: [
          if (!SendohConfig.paymentsLive) const TestPill(),
          IconButton(
              tooltip: t('Refresh'),
              onPressed: busy ? null : () => load(),
              icon: const Icon(Icons.refresh))
        ]),
        body: RefreshIndicator(
            onRefresh: () => load(),
            child: ListView(
                physics: const AlwaysScrollableScrollPhysics(),
                padding: const EdgeInsets.all(22),
                children: [
                  if (busy) const LinearProgressIndicator(),
                  if (error != null) ...[
                    Text(error!),
                    TextButton(
                        onPressed: busy ? null : () => load(),
                        child: Text(t('Retry')))
                  ],
                  if (!busy && error == null && rows.isEmpty)
                    Text(t('No contributions yet.')),
                  ...rows.map((raw) {
                    final p = Map<String, dynamic>.from(raw);
                    return ListTile(
                        contentPadding: EdgeInsets.zero,
                        title: Text(contributionTitle(p)),
                        subtitle: Text(
                            '${contributionStatusLabel(p['status'])} · ${methodLabel(p['method'])}'),
                        trailing: const Icon(Icons.chevron_right),
                        onTap: () => open(p));
                  }),
                  if (cursor != null)
                    OutlinedButton(
                        onPressed: busy ? null : () => load(more: true),
                        child: Text(t('Load older contributions'))),
                ])),
      );
}

String contributionTitle(Map<String, dynamic> p) =>
    '${p['payer_name'] ?? t('Contribution')} · ${coordinationMoney(p['amount'])}';

String contributionStatusLabel(Object? status) => switch (status) {
      'PENDING' => t('Awaiting confirmation'),
      'SUCCEEDED' => t('Confirmed'),
      'FAILED' => t('Unsuccessful'),
      'REFUNDED' => t('Refunded'),
      _ => t('Unknown'),
    };

String methodLabel(Object? method) =>
    method == 'MTN' ? t('MTN Mobile Money') : t('Orange Money');

/// After paying, the moment people are most open to it: invite them to run
/// their own collection. The growth loop from the go-to-market plan.
/// Your share, and what you approved when fees were added on top.
List<Widget> _amountRows(Map<String, dynamic> payment) {
  final share = payment['amount'];
  final charged = payment['charged_amount'];
  return [
    SummaryRow(t('Your share'), coordinationMoney(share)),
    ..._feeRows(payment['fees'], null),
    SummaryRow(t('Total'), coordinationMoney(charged ?? share), bold: true),
  ];
}

class _StartYourOwn extends StatelessWidget {
  const _StartYourOwn();
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(top: 20),
        child: SurfaceCard(
          color: SendohColors.canvas,
          child: Row(children: [
            const Icon(Icons.groups_outlined, color: SendohColors.teal),
            const SizedBox(width: 12),
            Expanded(
                child: Text(
                    t('Collecting money for something? Start your own collection.'),
                    style: SendohTextStyles.bodyMedium)),
            TextButton(
                onPressed: () => goHome(context), child: Text(t('Start'))),
          ]),
        ),
      );
}
