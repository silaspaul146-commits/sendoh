import 'package:sendoh_organizer/core/i18n.dart';
import 'dart:convert';
import 'dart:typed_data';
import 'package:flutter/material.dart';

abstract final class SendohColors {
  static const success = Color(0xFF10B981),
      warning = Color(0xFFF59E0B),
      error = Color(0xFFEF4444);
  static const teal = Color(0xFF008080),
      tealSoft = Color(0xFFE6FFFA),
      orange = Color(0xFFFF7A00);
  static const canvas = Color(0xFFFBF9F6),
      surface = Colors.white,
      border = Color(0xFFE1DFD9);
  static const ink = Color(0xFF0D3232),
      secondary = Color(0xFF718096),
      muted = Color(0xFF657069);
  static const green = Color(0xFF1E7A46),
      amber = Color(0xFF97690A),
      amberSoft = Color(0xFFFDF3DA),
      red = Color(0xFFB3261E),
      blue = Color(0xFF2A5DB0);
}

ThemeData sendohTheme() {
  final base = ThemeData(
      useMaterial3: true,
      scaffoldBackgroundColor: SendohColors.canvas,
      colorScheme: ColorScheme.fromSeed(
          seedColor: SendohColors.teal,
          primary: SendohColors.teal,
          secondary: SendohColors.orange,
          onPrimary: Colors.white,
          onSecondary: SendohColors.ink,
          surface: SendohColors.canvas,
          error: SendohColors.red));
  return base.copyWith(
    // One calm popup style everywhere: ink, rounded, floating above content.
    snackBarTheme: SnackBarThemeData(
        behavior: SnackBarBehavior.floating,
        backgroundColor: SendohColors.ink,
        elevation: 2,
        insetPadding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
        contentTextStyle:
            const TextStyle(color: Colors.white, fontSize: 14, height: 1.4),
        actionTextColor: SendohColors.tealSoft),
    textTheme: base.textTheme
        .apply(bodyColor: SendohColors.ink, displayColor: SendohColors.ink),
    appBarTheme: const AppBarTheme(
        centerTitle: true,
        elevation: 0,
        scrolledUnderElevation: 0,
        backgroundColor: SendohColors.canvas,
        foregroundColor: SendohColors.ink,
        titleTextStyle: TextStyle(
            fontSize: 17,
            fontWeight: FontWeight.w600,
            color: SendohColors.ink)),
    dividerTheme: const DividerThemeData(
        color: SendohColors.border, thickness: .6, space: 28),
    inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: SendohColors.surface,
        contentPadding:
            const EdgeInsets.symmetric(horizontal: 14, vertical: 15),
        labelStyle:
            const TextStyle(fontSize: 14, color: SendohColors.secondary),
        hintStyle: const TextStyle(fontSize: 14, color: SendohColors.muted),
        border: OutlineInputBorder(
            borderRadius: BorderRadius.circular(12),
            borderSide: const BorderSide(color: SendohColors.border)),
        enabledBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(12),
            borderSide: const BorderSide(color: SendohColors.border)),
        focusedBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(12),
            borderSide:
                const BorderSide(color: SendohColors.teal, width: 1.5))),
    filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
            minimumSize: const Size(double.infinity, 49),
            shape:
                RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
            textStyle:
                const TextStyle(fontSize: 14, fontWeight: FontWeight.w600))),
    outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
            minimumSize: const Size(double.infinity, 49),
            side: const BorderSide(color: SendohColors.border),
            shape:
                RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
            textStyle:
                const TextStyle(fontSize: 14, fontWeight: FontWeight.w600))),
    textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(
            textStyle:
                const TextStyle(fontSize: 13, fontWeight: FontWeight.w600))),
    navigationBarTheme: NavigationBarThemeData(
        backgroundColor: SendohColors.surface,
        indicatorColor: SendohColors.tealSoft,
        labelTextStyle: WidgetStateProperty.all(
            const TextStyle(fontSize: 11, color: SendohColors.teal))),
  );
}

class SendohMark extends StatelessWidget {
  const SendohMark({super.key, this.size = 38});
  final double size;
  @override
  Widget build(BuildContext context) =>
      CustomPaint(size: Size(size * 2 / 3, size), painter: _MarkPainter());
}

class _MarkPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    canvas.scale(size.width / 40, size.height / 60);
    final paint = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 7
      ..strokeCap = StrokeCap.round
      ..color = SendohColors.teal;
    canvas.drawPath(
        Path()
          ..moveTo(29, 15)
          ..lineTo(25, 10)
          ..cubicTo(17, 1, 3, 8, 5, 19)
          ..cubicTo(6, 24, 12, 29, 20, 37),
        paint);
    paint.color = SendohColors.orange;
    canvas.drawPath(
        Path()
          ..moveTo(11, 45)
          ..lineTo(15, 50)
          ..cubicTo(23, 59, 37, 52, 35, 41)
          ..cubicTo(34, 36, 28, 31, 20, 23),
        paint);
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}

class SendohBrand extends StatelessWidget {
  const SendohBrand({super.key, this.vertical = false});
  final bool vertical;
  @override
  Widget build(BuildContext context) {
    final parts = <Widget>[
      SendohMark(size: vertical ? 54 : 32),
      SizedBox(width: vertical ? 0 : 8, height: vertical ? 12 : 0),
      Text('SENDOH',
          style: TextStyle(
              fontSize: vertical ? 30 : 23,
              fontWeight: FontWeight.w700,
              letterSpacing: .4,
              color: SendohColors.teal))
    ];
    return vertical
        ? Column(mainAxisSize: MainAxisSize.min, children: parts)
        : Row(mainAxisSize: MainAxisSize.min, children: parts);
  }
}

class SurfaceCard extends StatelessWidget {
  const SurfaceCard(
      {super.key,
      required this.child,
      this.padding = const EdgeInsets.all(18),
      this.color = SendohColors.surface});
  final Widget child;
  final EdgeInsets padding;
  final Color color;
  @override
  Widget build(BuildContext context) => Container(
      padding: padding,
      decoration: BoxDecoration(
          color: color,
          borderRadius: BorderRadius.circular(16),
          border: Border.all(color: SendohColors.border, width: .7)),
      child: Material(type: MaterialType.transparency, child: child));
}

/// Up to two initials from a name: "Nadia Mbarga" → "NM", "@nadia" → "N".
/// Empty when the name has no letters (a phone number, an empty name), so
/// callers can show a person outline instead of "?" or "+".
String initialsOf(String? name) {
  final words = (name ?? '')
      .trim()
      .split(RegExp(r'\s+'))
      .map((w) => w.replaceAll(RegExp(r'^[^\p{L}]+', unicode: true), ''))
      .where((w) => w.isNotEmpty)
      .toList();
  if (words.isEmpty) return '';
  final picked = words.length == 1 ? [words.first] : [words.first, words.last];
  return picked.map((w) => w.characters.first.toUpperCase()).join();
}

/// Soft tints in the Sendoh family, so a list of people without photos
/// reads as people, not as a row of identical circles.
const _avatarTints = <(Color, Color)>[
  (SendohColors.tealSoft, SendohColors.teal),
  (Color(0xFFFFF1E3), Color(0xFF8A4300)),
  (Color(0xFFEAF2FB), Color(0xFF2A5DB0)),
  (Color(0xFFF1EEF9), Color(0xFF5B4B8A)),
  (Color(0xFFEDF6EE), SendohColors.green),
  (Color(0xFFFDF3DA), SendohColors.amber),
];

(Color, Color) avatarTint(String? name) {
  final key = (name ?? '').trim().toLowerCase();
  if (key.isEmpty) return _avatarTints.first;
  var hash = 0;
  for (final unit in key.codeUnits) {
    hash = (hash * 31 + unit) & 0x7fffffff;
  }
  return _avatarTints[hash % _avatarTints.length];
}

/// The one way to show a person. Shows their photo when there is a valid one,
/// otherwise their initials on a soft tint, otherwise a person outline.
/// A damaged photo never breaks the screen; it falls back to initials.
class PersonAvatar extends StatelessWidget {
  const PersonAvatar(this.name, {super.key, this.radius = 19, this.photo});
  final String? name;
  final double radius;

  /// Base64 image bytes, as the server stores them.
  final String? photo;

  @override
  Widget build(BuildContext context) {
    final fallback = _Initials(name: name, radius: radius);
    final bytes = _decode(photo);
    final Widget child = bytes == null
        ? fallback
        : ClipOval(
            child: Image.memory(bytes,
                width: radius * 2,
                height: radius * 2,
                fit: BoxFit.cover,
                gaplessPlayback: true,
                errorBuilder: (_, __, ___) => fallback));
    return Semantics(
        image: true,
        label: (name ?? '').trim().isEmpty ? null : name!.trim(),
        child: ExcludeSemantics(
            child: SizedBox.square(dimension: radius * 2, child: child)));
  }

  static Uint8List? _decode(String? photo) {
    if (photo == null || photo.isEmpty) return null;
    try {
      final bytes = base64Decode(photo);
      return bytes.isEmpty ? null : bytes;
    } catch (_) {
      return null;
    }
  }
}

class _Initials extends StatelessWidget {
  const _Initials({required this.name, required this.radius});
  final String? name;
  final double radius;
  @override
  Widget build(BuildContext context) {
    final letters = initialsOf(name);
    final (background, foreground) = avatarTint(name);
    return CircleAvatar(
        radius: radius,
        backgroundColor: background,
        child: letters.isEmpty
            ? Icon(Icons.person_outline, size: radius, color: foreground)
            : FittedBox(
                child: Padding(
                    padding: EdgeInsets.all(radius * .12),
                    child: Text(letters,
                        maxLines: 1,
                        textScaler: TextScaler.noScaling,
                        style: TextStyle(
                            fontSize: radius * (letters.length > 1 ? .72 : .85),
                            fontWeight: FontWeight.w600,
                            color: foreground)))));
  }
}

class CollectionSymbol extends StatelessWidget {
  const CollectionSymbol({super.key});
  @override
  Widget build(BuildContext context) => const CircleAvatar(
      backgroundColor: SendohColors.tealSoft,
      radius: 20,
      child: Icon(Icons.groups_outlined, color: SendohColors.teal, size: 23));
}

/// What people read for a payment state. The English keys stay the same for
/// filters and logic; only the words change: nobody is "Unpaid", they have not
/// paid *yet*, and "Pending" says nothing about what is happening.
String statusLabel(String key) => switch (key) {
      'Unpaid' => 'Not yet',
      'Pending' => 'Confirming',
      _ => key,
    };

class StatusBadge extends StatelessWidget {
  const StatusBadge(this.text, {super.key, this.pending = false});
  final String text;
  final bool pending;
  @override
  Widget build(BuildContext context) {
    final value = englishOf(text).toLowerCase();
    final failed = value.contains('failed') || value == 'declined';
    final waiting = pending ||
        value.contains('partial') ||
        value.contains('unpaid') ||
        value.contains('pending') ||
        value.contains('test');
    // Green only for money that is confirmed and done; never for anything waiting.
    final done = !waiting &&
        const {
          'paid',
          'delivered',
          'payout delivered',
          'settled',
          'target reached',
          'contributed',
        }.contains(value);
    final foreground = failed
        ? SendohColors.red
        : waiting
            ? SendohColors.amber
            : done
                ? SendohColors.green
                : SendohColors.teal;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 5),
      decoration: BoxDecoration(
          color: failed
              ? const Color(0xFFFCEBE9)
              : waiting
                  ? SendohColors.amberSoft
                  : done
                      ? const Color(0xFFE5F3EA)
                      : SendohColors.tealSoft,
          borderRadius: BorderRadius.circular(6)),
      child: Text(t(statusLabel(text)),
          style: TextStyle(
              fontSize: 10, fontWeight: FontWeight.w600, color: foreground)),
    );
  }
}

class SummaryRow extends StatelessWidget {
  const SummaryRow(this.label, this.value, {super.key, this.bold = false});
  final String label, value;
  final bool bold;
  @override
  Widget build(BuildContext context) => Padding(
      padding: const EdgeInsets.symmetric(vertical: 10),
      // Label on the left, amount against the right edge, both wrap if long.
      child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Flexible(
                child: Text(label,
                    style: TextStyle(
                        fontSize: 13,
                        color: SendohColors.secondary,
                        fontWeight: bold ? FontWeight.w600 : null))),
            const SizedBox(width: 16),
            Flexible(
                child: Text(value,
                    textAlign: TextAlign.right,
                    style: TextStyle(
                        fontSize: 13,
                        color: bold ? SendohColors.teal : SendohColors.ink,
                        fontWeight: FontWeight.w600)))
          ]));
}

class EmptyState extends StatelessWidget {
  const EmptyState(
      {super.key,
      required this.title,
      required this.message,
      this.icon = Icons.groups_outlined});
  final String title, message;
  final IconData icon;
  @override
  Widget build(BuildContext context) => Padding(
      padding: const EdgeInsets.symmetric(vertical: 32, horizontal: 12),
      child: Column(children: [
        CircleAvatar(
            radius: 28,
            backgroundColor: SendohColors.tealSoft,
            child: Icon(icon, color: SendohColors.teal, size: 28)),
        const SizedBox(height: 16),
        Text(title,
            style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 16)),
        const SizedBox(height: 8),
        Text(message,
            textAlign: TextAlign.center,
            style: const TextStyle(
                fontSize: 13, height: 1.6, color: SendohColors.secondary))
      ]));
}

String displayDate(dynamic raw) {
  if (raw == null) {
    return t('No deadline');
  }
  final date = DateTime.tryParse(raw.toString());
  if (date == null) {
    return t('No deadline');
  }
  final d = date.toUtc().add(const Duration(hours: 1));
  final months = [
    t('Jan'),
    t('Feb'),
    t('Mar'),
    t('Apr'),
    t('May'),
    t('Jun'),
    t('Jul'),
    t('Aug'),
    t('Sep'),
    t('Oct'),
    t('Nov'),
    t('Dec')
  ];
  return '${d.day} ${months[d.month - 1]} ${d.year}';
}

class MemberAvatar extends StatelessWidget {
  const MemberAvatar(this.person, {super.key, this.radius = 18});
  final Map<String, dynamic> person;
  final double radius;
  @override
  Widget build(BuildContext context) {
    final name = (person['name'] ?? person['display_name'])?.toString();
    final photo = person['avatar'];
    return PersonAvatar(name,
        radius: radius, photo: photo is String ? photo : null);
  }
}

abstract final class SendohTextStyles {
  static const displayLarge = TextStyle(
      fontSize: 28,
      height: 1.2,
      fontWeight: FontWeight.w800,
      color: SendohColors.ink);
  static const headingMedium = TextStyle(
      fontSize: 20,
      height: 1.3,
      fontWeight: FontWeight.w700,
      color: SendohColors.ink);
  static const titleSmall = TextStyle(
      fontSize: 16,
      height: 1.4,
      fontWeight: FontWeight.w600,
      color: SendohColors.ink);
  static const bodyMedium =
      TextStyle(fontSize: 14, height: 1.5, color: SendohColors.ink);
  static const caption = TextStyle(
      fontSize: 12,
      height: 1.4,
      fontWeight: FontWeight.w500,
      color: SendohColors.secondary);
  static const badgeLabel = TextStyle(
      fontSize: 11,
      height: 1,
      fontWeight: FontWeight.w700,
      color: SendohColors.teal);
}

/// A still placeholder the shape of the content that is coming. No shimmer:
/// calm, and it never keeps a test or a slow phone busy animating.
class SkeletonBox extends StatelessWidget {
  const SkeletonBox(
      {super.key,
      this.width,
      this.height = 14,
      this.radius = 7,
      this.color = const Color(0xFFEDEAE4)});
  final double? width;
  final double height, radius;
  final Color color;
  @override
  Widget build(BuildContext context) => Container(
      width: width,
      height: height,
      decoration: BoxDecoration(
          color: color, borderRadius: BorderRadius.circular(radius)));
}

/// Placeholder rows for a list that is still loading: avatar, name, detail.
class SkeletonRows extends StatelessWidget {
  const SkeletonRows({super.key, this.count = 3});
  final int count;
  @override
  Widget build(BuildContext context) => Column(children: [
        for (var i = 0; i < count; i++)
          const Padding(
              padding: EdgeInsets.symmetric(vertical: 12),
              child: Row(children: [
                SkeletonBox(width: 40, height: 40, radius: 20),
                SizedBox(width: 14),
                Expanded(
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                      SkeletonBox(width: 160),
                      SizedBox(height: 8),
                      SkeletonBox(width: 90, height: 10),
                    ])),
              ])),
      ]);
}

/// One quiet marker for test money, in the top bar. Tapping it explains.
/// Replaces sandbox lines repeated through each screen.
class TestPill extends StatelessWidget {
  const TestPill({super.key});
  @override
  Widget build(BuildContext context) => Padding(
      padding: const EdgeInsets.only(right: 12),
      child: Center(
          child: Semantics(
              button: true,
              label: t('Test payments'),
              child: InkWell(
                  borderRadius: BorderRadius.circular(20),
                  onTap: () => showInfo(
                      context,
                      t('Test payments'),
                      t(
                          'This version uses test Mobile Money. No real money moves, and receipts are not proof of a real payment.')),
                  child: Container(
                      padding: const EdgeInsets.symmetric(
                          horizontal: 10, vertical: 5),
                      decoration: BoxDecoration(
                          color: const Color(0xFFFFF1E3),
                          borderRadius: BorderRadius.circular(20)),
                      child: Text(t('Test'),
                          style: const TextStyle(
                              fontSize: 12,
                              fontWeight: FontWeight.w700,
                              color: Color(0xFF8A4300))))))));
}

/// Explanations live here, a tap away, instead of as paragraphs on the screen.
Future<void> showInfo(BuildContext context, String title, String body) =>
    showModalBottomSheet<void>(
        context: context,
        showDragHandle: true,
        backgroundColor: SendohColors.surface,
        builder: (context) => SafeArea(
            child: Padding(
                padding: const EdgeInsets.fromLTRB(24, 0, 24, 24),
                child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text(title, style: SendohTextStyles.headingMedium),
                      const SizedBox(height: 10),
                      Text(body, style: SendohTextStyles.bodyMedium),
                      const SizedBox(height: 20),
                      FilledButton(
                          onPressed: () => Navigator.pop(context),
                          child: Text(t('Got it'))),
                    ]))));

/// The signed-in app (the tabs) is pushed on top of sign-in under this name,
/// so "go home" stops there and never falls back to the sign-in screen.
const homeRouteName = 'sendoh-home';

/// Each bump asks the tabs to show Home.
final homeTabRequests = ValueNotifier<int>(0);

/// Back to Home: close everything above the tabs, then show the Home tab.
void goHome(BuildContext context) {
  Navigator.of(context, rootNavigator: true).popUntil(
      (route) => route.settings.name == homeRouteName || route.isFirst);
  homeTabRequests.value++;
}

/// Once money or a request is on its way, the person goes straight back home
/// and one calm popup says what happens next. Push tells them the outcome.
void finishToHome(BuildContext context,
    {required IconData icon, required String title, required String body}) {
  final nav = Navigator.of(context, rootNavigator: true);
  goHome(context);
  showModalBottomSheet<void>(
      context: nav.context,
      showDragHandle: true,
      backgroundColor: SendohColors.surface,
      builder: (sheet) => SafeArea(
          child: Padding(
              padding: const EdgeInsets.fromLTRB(24, 0, 24, 24),
              child: Column(mainAxisSize: MainAxisSize.min, children: [
                CircleAvatar(
                    radius: 32,
                    backgroundColor: SendohColors.teal.withValues(alpha: .1),
                    child: Icon(icon, color: SendohColors.teal, size: 32)),
                const SizedBox(height: 16),
                Text(title,
                    textAlign: TextAlign.center,
                    style: SendohTextStyles.headingMedium),
                const SizedBox(height: 8),
                Text(body,
                    textAlign: TextAlign.center,
                    style: SendohTextStyles.bodyMedium
                        .copyWith(color: SendohColors.secondary)),
                const SizedBox(height: 24),
                SizedBox(
                    width: double.infinity,
                    child: FilledButton(
                        onPressed: () => Navigator.pop(sheet),
                        child: Text(t('Got it')))),
              ]))));
}

/// A small (i) that opens [showInfo].
class InfoButton extends StatelessWidget {
  const InfoButton(this.title, this.body, {super.key});
  final String title, body;
  @override
  Widget build(BuildContext context) => IconButton(
      tooltip: title,
      visualDensity: VisualDensity.compact,
      onPressed: () => showInfo(context, title, body),
      icon: const Icon(Icons.info_outline,
          size: 18, color: SendohColors.secondary));
}

/// The centre of a status screen: one icon, one line, one short sentence.
class StatusHero extends StatelessWidget {
  const StatusHero(
      {super.key,
      required this.icon,
      required this.title,
      this.body,
      this.tone = SendohColors.teal,
      this.busy = false});
  final IconData icon;
  final String title;
  final String? body;
  final Color tone;
  final bool busy;
  @override
  Widget build(BuildContext context) => Semantics(
      liveRegion: true,
      child: Column(children: [
        SizedBox(
            width: 84,
            height: 84,
            child: Stack(alignment: Alignment.center, children: [
              if (busy)
                SizedBox.expand(
                    child: CircularProgressIndicator(
                        strokeWidth: 2.5,
                        color: tone,
                        backgroundColor: tone.withValues(alpha: .12))),
              CircleAvatar(
                  radius: 34,
                  backgroundColor: tone.withValues(alpha: .1),
                  child: Icon(icon, color: tone, size: 34)),
            ])),
        const SizedBox(height: 18),
        Text(title,
            textAlign: TextAlign.center, style: SendohTextStyles.headingMedium),
        if (body != null) ...[
          const SizedBox(height: 8),
          Text(body!,
              textAlign: TextAlign.center,
              style: SendohTextStyles.bodyMedium
                  .copyWith(color: SendohColors.secondary)),
        ],
      ]));
}

/// The deep teal card: profile, Home's month, a collection's progress.
/// One calm surface for "this is yours, it's safe".
class DeepTealCard extends StatelessWidget {
  const DeepTealCard(
      {super.key,
      required this.child,
      this.padding = const EdgeInsets.all(20)});
  final Widget child;
  final EdgeInsets padding;
  @override
  Widget build(BuildContext context) => ClipRRect(
      borderRadius: BorderRadius.circular(22),
      child: Container(
          decoration: const BoxDecoration(
              gradient: LinearGradient(
                  begin: Alignment.topLeft,
                  end: Alignment.bottomRight,
                  colors: [Color(0xFF0B5E57), Color(0xFF0A4F4A)])),
          child: Stack(children: [
            // Quiet rings in the corner.
            for (final r in const [150.0, 110.0, 70.0])
              Positioned(
                  right: -r / 2 + 10,
                  bottom: -r / 2 + 10,
                  child: Container(
                      width: r,
                      height: r,
                      decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          border: Border.all(
                              color: Colors.white.withValues(alpha: .06),
                              width: 14)))),
            Padding(padding: padding, child: child),
          ])));
}
