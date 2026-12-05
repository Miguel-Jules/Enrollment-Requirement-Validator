import 'dart:async';
import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:http/http.dart' as http;

typedef Json = Map<String, dynamic>;
const ink = Color(0xff182e2d);
const forest = Color(0xff122d2a);
const green = Color(0xff28604e);
const paper = Color(0xfff3f5f0);
const border = Color(0xffe0e6de);
const muted = Color(0xff526660);
const gold = Color(0xfff1d7a0);
const white = Colors.white;

void main() => runApp(const EnrollmentApp());

class ApiError implements Exception {
  const ApiError(this.message, [this.status = 0]);
  final String message;
  final int status;
}

class Api {
  final baseUrl = const String.fromEnvironment('API_BASE');
  String? token;

  Future<Json> request(String path, {Json? body}) async {
    final base = baseUrl.isEmpty ? Uri.base.origin : baseUrl;
    final uri = Uri.parse('$base/api/$path');
    final headers = {
      'Accept': 'application/json',
      if (body != null) 'Content-Type': 'application/json',
      if (token != null) 'Authorization': 'Bearer $token',
    };
    try {
      final response = await (body == null
              ? http.get(uri, headers: headers)
              : http.post(uri, headers: headers, body: jsonEncode(body)))
          .timeout(const Duration(seconds: 8));
      final result = jsonDecode(utf8.decode(response.bodyBytes)) as Json;
      if (response.statusCode >= 400) {
        throw ApiError(result['error'] as String? ?? 'Request failed.',
            response.statusCode);
      }
      return result;
    } on TimeoutException {
      throw const ApiError('The service took too long to reply. Try again.');
    } on http.ClientException {
      throw const ApiError(
          'The service could not be reached. Check the connection and try again.');
    } on FormatException {
      throw const ApiError('The service returned an unexpected response.');
    }
  }
}

List<Json> children(Json data, String key) =>
    (data[key] as List<dynamic>? ?? []).cast<Json>();

const months = [
  'Jan',
  'Feb',
  'Mar',
  'Apr',
  'May',
  'Jun',
  'Jul',
  'Aug',
  'Sep',
  'Oct',
  'Nov',
  'Dec'
];

String displayDate(int seconds, {bool withTime = false}) {
  final date = DateTime.fromMillisecondsSinceEpoch(seconds * 1000, isUtc: true)
      .add(const Duration(hours: 8));
  final hour = date.hour.toString().padLeft(2, '0');
  final minute = date.minute.toString().padLeft(2, '0');
  return '${months[date.month - 1]} ${date.day}, ${date.year}${withTime ? ' · $hour:$minute PHT' : ''}';
}

class EnrollmentApp extends StatelessWidget {
  const EnrollmentApp({super.key});

  @override
  Widget build(BuildContext context) => MaterialApp(
        debugShowCheckedModeBanner: false,
        title: 'Enrollment Requirement Validator',
        theme: ThemeData(
          colorScheme: ColorScheme.fromSeed(seedColor: green, surface: white),
          scaffoldBackgroundColor: paper,
          textTheme: const TextTheme(
            headlineLarge: TextStyle(
                fontSize: 33,
                fontWeight: FontWeight.w700,
                height: 1.12,
                letterSpacing: -1.15,
                color: ink),
            headlineSmall: TextStyle(
                fontSize: 23,
                fontWeight: FontWeight.w700,
                letterSpacing: -.5,
                color: ink),
            titleMedium: TextStyle(
                fontSize: 15, fontWeight: FontWeight.w700, color: ink),
            bodyMedium: TextStyle(fontSize: 14, height: 1.45, color: ink),
            bodySmall: TextStyle(fontSize: 12, height: 1.4, color: muted),
          ),
          inputDecorationTheme: InputDecorationTheme(
            filled: true,
            fillColor: const Color(0xfff8f9f6),
            border: OutlineInputBorder(
                borderRadius: BorderRadius.circular(9),
                borderSide: const BorderSide(color: border)),
            enabledBorder: OutlineInputBorder(
                borderRadius: BorderRadius.circular(9),
                borderSide: const BorderSide(color: border)),
          ),
          filledButtonTheme: FilledButtonThemeData(
              style: FilledButton.styleFrom(
            backgroundColor: green,
            foregroundColor: white,
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 17),
            shape:
                RoundedRectangleBorder(borderRadius: BorderRadius.circular(9)),
          )),
        ),
        home: const Workspace(),
      );
}

class Workspace extends StatefulWidget {
  const Workspace({super.key});

  @override
  State<Workspace> createState() => _WorkspaceState();
}

class _WorkspaceState extends State<Workspace> {
  final api = Api();
  final username = TextEditingController();
  final password = TextEditingController();
  final note = TextEditingController();
  final inputs = <String, TextEditingController>{};
  final form = GlobalKey<FormState>();
  Json? user;
  List<Json> cases = [];
  int? selected;
  int tab = 0;
  bool busy = false;
  bool loaded = false;
  String? error;
  String? notice;

  bool get reviewer => user?['role'] == 'reviewer';
  Json? get current =>
      cases.where((item) => item['id'] == selected).firstOrNull;

  @override
  void dispose() {
    username.dispose();
    password.dispose();
    note.dispose();
    for (final controller in inputs.values) {
      controller.dispose();
    }
    super.dispose();
  }

  void run(Future<void> Function() action) async {
    if (busy) return;
    setState(() {
      busy = true;
      error = null;
      notice = null;
    });
    try {
      await action();
    } on ApiError catch (exception) {
      if (!mounted) return;
      if (exception.status == 401 && user != null) clearSession();
      error = exception.message;
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  void clearSession() {
    api.token = null;
    user = null;
    cases = [];
    selected = null;
    loaded = false;
    tab = 0;
    note.clear();
    for (final control in inputs.values) {
      control.clear();
    }
  }

  Future<void> signIn() async {
    if (!(form.currentState?.validate() ?? false)) return;
    final result = await api.request('session', body: {
      'username': username.text.trim(),
      'password': password.text,
    });
    api.token = result['token'] as String;
    user = result['user'] as Json;
    password.clear();
    await refreshCases();
  }

  Future<void> refreshCases({bool preserveDraft = false}) async {
    final oldSelection = selected;
    cases = children(await api.request('cases'), 'cases');
    if (current == null) selected = cases.firstOrNull?['id'] as int?;
    if (!preserveDraft || oldSelection != selected) fillInputs();
    loaded = true;
  }

  void fillInputs() {
    note.clear();
    if (current == null) return;
    for (final item in children(current!, 'items')) {
      final controller =
          inputs.putIfAbsent(item['code'] as String, TextEditingController.new);
      controller.text = item['value'] as String? ?? '';
    }
  }

  Future<void> submit() async {
    if (!(form.currentState?.validate() ?? false)) return;
    final payload = {
      for (final item in inputs.entries)
        if (item.value.text.trim().isNotEmpty) item.key: item.value.text.trim(),
    };
    await api.request('cases/$selected/submit', body: {'items': payload});
    await refreshCases();
    notice = 'Your checklist was saved.';
  }

  Future<void> review(String decision) async {
    await api.request('cases/$selected/review',
        body: {'decision': decision, 'note': note.text.trim()});
    await refreshCases();
    notice = decision == 'verify'
        ? 'Enrollment requirements verified.'
        : 'Checklist returned for correction.';
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        body: user == null ? loginPage(context) : workPage(context),
      );

  Widget loginPage(BuildContext context) =>
      LayoutBuilder(builder: (context, box) {
        final wide = box.maxWidth >= 790;
        final left = Container(
          color: forest,
          padding: EdgeInsets.all(wide ? 56 : 26),
          child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                const Brand(),
                SizedBox(height: wide ? 60 : 25),
                Text('Enrollment Requirement\nValidator',
                    style: TextStyle(
                        color: white,
                        fontWeight: FontWeight.w700,
                        fontSize: wide ? 52 : 32,
                        height: 1.08,
                        letterSpacing: wide ? -2 : -1)),
                const SizedBox(height: 18),
                const Text(
                    'Submit requirements, track missing items, and see when your checklist has been verified.',
                    style: TextStyle(
                        color: Color(0xffc8dbd1), fontSize: 16, height: 1.55)),
                if (wide) ...[
                  const SizedBox(height: 45),
                  const Divider(color: Color(0xff35524b)),
                  const SizedBox(height: 18),
                  const Text('Project 23  /  Aldrich Miguel',
                      style:
                          TextStyle(color: gold, fontWeight: FontWeight.w600)),
                ],
              ]),
        );
        final right = Container(
          color: paper,
          alignment: Alignment.center,
          padding: EdgeInsets.all(wide ? 48 : 20),
          child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: Panel(
                padding: 30,
                child: Form(
                    key: form,
                    child: Column(
                        mainAxisSize: MainAxisSize.min,
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          const Align(
                            alignment: Alignment.centerLeft,
                            child: IconBox(icon: Icons.lock_outline_rounded),
                          ),
                          const SizedBox(height: 16),
                          Text('Sign in',
                              style: Theme.of(context).textTheme.headlineLarge),
                          const SizedBox(height: 6),
                          const Text('Enter your assigned portal account.',
                              style: TextStyle(color: muted)),
                          const SizedBox(height: 22),
                          TextFormField(
                              controller: username,
                              decoration: const InputDecoration(
                                  labelText: 'Username',
                                  prefixIcon: Icon(Icons.person_outline)),
                              autofillHints: const [AutofillHints.username],
                              validator: (value) =>
                                  value?.trim().isEmpty ?? true
                                      ? 'Enter your username.'
                                      : null),
                          const SizedBox(height: 12),
                          TextFormField(
                              controller: password,
                              obscureText: true,
                              decoration: const InputDecoration(
                                  labelText: 'Password',
                                  prefixIcon: Icon(Icons.key_outlined)),
                              autofillHints: const [AutofillHints.password],
                              onFieldSubmitted: (_) => run(signIn),
                              validator: (value) => value?.isEmpty ?? true
                                  ? 'Enter your password.'
                                  : null),
                          if (error != null) ...[
                            const SizedBox(height: 14),
                            Message(text: error!, danger: true)
                          ],
                          const SizedBox(height: 20),
                          FilledButton(
                              onPressed: busy ? null : () => run(signIn),
                              child: Text(busy ? 'Signing in…' : 'Sign in')),
                          const SizedBox(height: 16),
                          const Text(
                              'Local demo workspace · use fictional records only',
                              textAlign: TextAlign.center,
                              style: TextStyle(color: muted, fontSize: 11)),
                        ])),
              )),
        );
        return SingleChildScrollView(
          child: wide
              ? IntrinsicHeight(
                  child: Row(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                      Expanded(
                          child: ConstrainedBox(
                              constraints:
                                  BoxConstraints(minHeight: box.maxHeight),
                              child: left)),
                      Expanded(child: right),
                    ]))
              : Column(children: [
                  SizedBox(width: double.infinity, child: left),
                  right
                ]),
        );
      });

  Widget workPage(BuildContext context) =>
      LayoutBuilder(builder: (context, box) {
        final wide = box.maxWidth >= 950;
        final labels = reviewer
            ? ['Review queue', 'Activity & automation']
            : ['My checklist', 'Activity'];
        final icons = [Icons.fact_check_outlined, Icons.history_rounded];
        void selectTab(int index) => setState(() {
              tab = index;
              notice = null;
              error = null;
            });
        final signOut = OutlinedButton.icon(
          icon: const Icon(Icons.logout, size: 17),
          label: const Text('Sign out'),
          onPressed: busy
              ? null
              : () => run(() async {
                    try {
                      await api.request('logout', body: {});
                    } finally {
                      if (mounted) clearSession();
                    }
                  }),
        );
        final sidebar = Container(
          width: 244,
          color: forest,
          padding: const EdgeInsets.fromLTRB(19, 30, 19, 23),
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            const Brand(),
            const SizedBox(height: 53),
            Text(reviewer ? 'REVIEWER WORKSPACE' : 'STUDENT WORKSPACE',
                style: const TextStyle(
                    fontSize: 10,
                    letterSpacing: 1.5,
                    color: Color(0xffa9c6b8),
                    fontWeight: FontWeight.w700)),
            const SizedBox(height: 12),
            for (var index = 0; index < labels.length; index++)
              Padding(
                  padding: const EdgeInsets.only(bottom: 6),
                  child: Material(
                    color: tab == index
                        ? const Color(0xff295249)
                        : Colors.transparent,
                    borderRadius: BorderRadius.circular(8),
                    child: ListTile(
                      shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(8)),
                      leading: Icon(icons[index],
                          color: tab == index ? gold : const Color(0xffbed1c9),
                          size: 21),
                      title: Text(labels[index],
                          style: TextStyle(
                              color: tab == index
                                  ? white
                                  : const Color(0xffc8dbd1),
                              fontSize: 13,
                              fontWeight: FontWeight.w600)),
                      onTap: () => selectTab(index),
                    ),
                  )),
            const Spacer(),
            const Divider(color: Color(0xff35524b)),
            const SizedBox(height: 10),
            const Text('Aldrich Miguel',
                style: TextStyle(color: white, fontWeight: FontWeight.w600)),
            const Text('Project 23 · Enrollment validator',
                style: TextStyle(color: Color(0xffa9c6b8), fontSize: 11)),
          ]),
        );
        final content = Column(children: [
          Container(
              color: white,
              padding: EdgeInsets.symmetric(
                  horizontal: wide ? 34 : 14, vertical: 10),
              child: Row(children: [
                if (!wide)
                  const Padding(
                      padding: EdgeInsets.only(right: 10),
                      child: Icon(Icons.school_outlined, color: green)),
                Expanded(
                    child: Text(
                        wide
                            ? 'Enrollment Services  /  ${labels[tab]}'
                            : 'Enrollment Services',
                        style: const TextStyle(
                            color: muted,
                            fontSize: 13,
                            fontWeight: FontWeight.w600))),
                if (wide) ...[
                  const Icon(Icons.account_circle_outlined,
                      color: muted, size: 21),
                  const SizedBox(width: 8),
                  Text(user!['name'] as String,
                      style: const TextStyle(fontWeight: FontWeight.w700)),
                  const SizedBox(width: 17),
                ],
                signOut,
              ])),
          if (!wide)
            Container(
                color: const Color(0xffe6ede5),
                child: Row(children: [
                  for (var index = 0; index < labels.length; index++)
                    Expanded(
                        child: TextButton.icon(
                      icon: Icon(icons[index], size: 17),
                      label: Text(labels[index]),
                      onPressed: () => selectTab(index),
                      style: TextButton.styleFrom(
                          foregroundColor: tab == index ? green : muted,
                          textStyle:
                              const TextStyle(fontWeight: FontWeight.w700)),
                    )),
                ])),
          if (busy) const LinearProgressIndicator(minHeight: 3),
          Expanded(
              child: SingleChildScrollView(
            padding: EdgeInsets.symmetric(
                horizontal: wide ? 34 : 15, vertical: wide ? 29 : 18),
            child: Center(
                child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 1150),
              child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    hero(context, labels[tab]),
                    if (error != null) ...[
                      const SizedBox(height: 14),
                      Message(text: error!, danger: true)
                    ],
                    if (notice != null) ...[
                      const SizedBox(height: 14),
                      Message(text: notice!)
                    ],
                    const SizedBox(height: 18),
                    if (reviewer && cases.isNotEmpty) ...[
                      casePicker(),
                      const SizedBox(height: 16)
                    ],
                    if (loaded && current == null)
                      const Panel(
                          child: Text('No enrollment cases are available.')),
                    if (current != null) ...[
                      ...overview(current!),
                      const SizedBox(height: 12),
                      Message(text: nextStep(current!)),
                      const SizedBox(height: 17),
                      if (tab == 0)
                        checklist(context, current!)
                      else
                        activity(context, current!),
                    ],
                  ]),
            )),
          )),
        ]);
        return wide
            ? Row(children: [sidebar, Expanded(child: content)])
            : content;
      });

  Widget hero(BuildContext context, String label) => Container(
        padding: const EdgeInsets.all(25),
        decoration: BoxDecoration(
          gradient: const LinearGradient(colors: [forest, Color(0xff2c5c4c)]),
          borderRadius: BorderRadius.circular(15),
        ),
        child: Row(children: [
          Expanded(
              child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                Text(label,
                    style: Theme.of(context)
                        .textTheme
                        .headlineLarge
                        ?.copyWith(color: white)),
                const SizedBox(height: 8),
                Text(
                    tab == 1
                        ? 'Review notices, decisions, and status updates.'
                        : reviewer
                            ? 'Review submitted references and verify eligible cases.'
                            : 'Submit your references and follow your verification status.',
                    style: const TextStyle(
                        color: Color(0xffd5e6dd), fontSize: 14)),
              ])),
          const SizedBox(width: 8),
          IconButton.filledTonal(
            tooltip: 'Refresh status',
            onPressed: busy
                ? null
                : () => run(() => refreshCases(preserveDraft: !reviewer)),
            icon: const Icon(Icons.refresh_rounded),
          ),
        ]),
      );

  String nextStep(Json entry) {
    switch (entry['status']) {
      case 'Complete':
        return 'Complete: the verified checklist is locked. Open Activity to see the review history.';
      case 'Ready for review':
        return reviewer
            ? 'Next: check all three references, then verify or return the checklist with a correction note.'
            : 'Next: wait for the reviewer. Use Refresh status to check for a decision.';
      case 'Returned':
        return reviewer
            ? 'Next: wait for the student to address your correction note and resubmit.'
            : 'Next: read the correction note, update your references, then select Save corrections.';
      case 'Needs correction':
        return reviewer
            ? 'Next: wait for missing references. Open Activity & automation to check follow-up jobs.'
            : 'Next: fill in the missing references and select Save corrections. Open Activity for reminders.';
      default:
        return reviewer
            ? 'Next: wait for the student to submit this checklist.'
            : 'Next: enter your available references and select Submit checklist. Missing items can be completed later.';
    }
  }

  Widget casePicker() => Panel(
        padding: 15,
        child: DropdownButtonFormField<int>(
          key: ValueKey(selected),
          initialValue: selected,
          decoration: const InputDecoration(
              labelText: 'Enrollment case', prefixIcon: Icon(Icons.search)),
          isExpanded: true,
          items: [
            for (final entry in cases)
              DropdownMenuItem(
                value: entry['id'] as int,
                child: Text(
                    '${entry['student']} · ERV-${entry['id']} · ${entry['status']}',
                    overflow: TextOverflow.ellipsis),
              )
          ],
          onChanged: busy
              ? null
              : (value) => setState(() {
                    selected = value;
                    notice = null;
                    error = null;
                    fillInputs();
                  }),
        ),
      );

  List<Widget> overview(Json entry) {
    final items = children(entry, 'items');
    final submitted = items.where((item) => item['value'] != null).length;
    return [
      LayoutBuilder(builder: (context, box) {
        final values = [
          (Icons.badge_outlined, 'Case status', entry['status'] as String),
          (
            Icons.checklist_rounded,
            'References submitted',
            '$submitted of ${items.length}'
          ),
          (
            Icons.event_outlined,
            'Checklist deadline',
            displayDate(entry['deadline'] as int, withTime: true)
          ),
        ];
        final width =
            box.maxWidth >= 680 ? (box.maxWidth - 24) / 3 : box.maxWidth;
        return Wrap(spacing: 12, runSpacing: 8, children: [
          for (final (icon, title, value) in values)
            SizedBox(
                width: width,
                child: Panel(
                    padding: 14,
                    child: Row(children: [
                      IconBox(icon: icon),
                      const SizedBox(width: 11),
                      Expanded(
                          child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                            Text(title,
                                style: const TextStyle(
                                    color: muted, fontSize: 12)),
                            Text(value,
                                style: const TextStyle(
                                    color: ink,
                                    fontSize: 15,
                                    fontWeight: FontWeight.w700)),
                          ])),
                    ]))),
        ]);
      }),
      if (entry['feedback'] != null) ...[
        const SizedBox(height: 12),
        Message(text: entry['feedback'] as String, danger: true),
      ],
    ];
  }

  Widget checklist(BuildContext context, Json entry) {
    final complete = entry['status'] == 'Complete';
    final ready = entry['status'] == 'Ready for review';
    return Panel(
        child: Form(
            key: form,
            child:
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text('Requirement checklist',
                  style: Theme.of(context).textTheme.headlineSmall),
              const SizedBox(height: 4),
              Text(
                  reviewer
                      ? 'Compare each submitted reference with the approved checklist.'
                      : 'Enter the reference for each item you have. You can return to complete missing items.',
                  style: const TextStyle(color: muted)),
              const SizedBox(height: 14),
              for (final item in children(entry, 'items')) ...[
                const Divider(color: border),
                Padding(
                    padding: const EdgeInsets.symmetric(vertical: 9),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(children: [
                          Expanded(
                              child: Text(item['title'] as String,
                                  style:
                                      Theme.of(context).textTheme.titleMedium)),
                          StatusTag(
                              text: item['value'] == null
                                  ? 'Missing'
                                  : 'Submitted',
                              positive: item['value'] != null),
                        ]),
                        const SizedBox(height: 3),
                        Text(item['description'] as String,
                            style: Theme.of(context).textTheme.bodySmall),
                        if (reviewer || complete)
                          Padding(
                              padding: const EdgeInsets.only(top: 7),
                              child: Text(item['value'] as String? ??
                                  'No reference provided.')),
                        if (!reviewer && !complete)
                          Padding(
                              padding: const EdgeInsets.only(top: 8),
                              child: SizedBox(
                                  width: 390,
                                  child: TextFormField(
                                    controller: inputs[item['code']],
                                    enabled: !busy,
                                    maxLength: 32,
                                    decoration: InputDecoration(
                                        labelText: '${item['title']} reference',
                                        counterText: ''),
                                    validator: (value) {
                                      final trimmed = value?.trim() ?? '';
                                      if (trimmed.isNotEmpty &&
                                          !RegExp(r'^[A-Za-z0-9][A-Za-z0-9-]{2,31}$')
                                              .hasMatch(trimmed)) {
                                        return 'Use 3–32 letters, numbers, or hyphens.';
                                      }
                                      return null;
                                    },
                                  ))),
                      ],
                    )),
              ],
              const SizedBox(height: 13),
              if (!reviewer && !complete)
                FilledButton.icon(
                    onPressed: busy ? null : () => run(submit),
                    icon: const Icon(Icons.send_outlined, size: 18),
                    label: Text(entry['status'] == 'Draft'
                        ? 'Submit checklist'
                        : 'Save corrections')),
              if (complete)
                const Message(
                    text:
                        'Verification complete. Your enrollment checklist has been approved.'),
              if (reviewer && ready) ...[
                SizedBox(
                    width: 470,
                    child: TextField(
                        controller: note,
                        maxLength: 200,
                        decoration: const InputDecoration(
                            labelText: 'Correction note',
                            helperText:
                                'Enter a reason when returning the checklist.'))),
                const SizedBox(height: 10),
                Wrap(spacing: 10, runSpacing: 8, children: [
                  FilledButton.icon(
                      onPressed:
                          busy ? null : () => run(() => review('verify')),
                      icon: const Icon(Icons.verified_outlined),
                      label: const Text('Verify checklist')),
                  OutlinedButton(
                      onPressed:
                          busy ? null : () => run(() => review('return')),
                      child: const Text('Return for correction')),
                ]),
              ],
            ])));
  }

  Widget activity(BuildContext context, Json entry) {
    final events = children(entry, 'events');
    final jobs = children(entry, 'jobs');
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      if (reviewer)
        Panel(
            child:
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('Automation queue',
              style: Theme.of(context).textTheme.headlineSmall),
          const SizedBox(height: 8),
          if (jobs.isEmpty)
            const Text('There are no scheduled jobs for this case.'),
          for (final job in jobs)
            Padding(
                padding: const EdgeInsets.symmetric(vertical: 8),
                child: Wrap(
                    spacing: 12,
                    runSpacing: 6,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      Text('${job['kind']} · ${job['attempts']} attempt(s)',
                          style: const TextStyle(fontWeight: FontWeight.w700)),
                      StatusTag(
                          text: job['state'] as String,
                          positive:
                              ['Handled', 'Delivered'].contains(job['state'])),
                      if (job['state'] == 'Manual review')
                        OutlinedButton(
                          onPressed: busy
                              ? null
                              : () => run(() async {
                                    await api.request('cases/$selected/manual',
                                        body: {'job_id': job['id']});
                                    await refreshCases();
                                    notice = 'Manual follow-up recorded.';
                                  }),
                          child: const Text('Record manual follow-up'),
                        ),
                    ])),
        ])),
      if (reviewer) const SizedBox(height: 14),
      Panel(
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('Case activity', style: Theme.of(context).textTheme.headlineSmall),
        const SizedBox(height: 10),
        if (events.isEmpty)
          const Text(
              'No activity yet. Updates will appear here after submission.'),
        for (final event in events)
          ListTile(
            contentPadding: EdgeInsets.zero,
            leading: const IconBox(icon: Icons.schedule_outlined),
            title: Text(event['message'] as String,
                style: Theme.of(context).textTheme.titleMedium),
            subtitle: Text(
                '${event['actor']}  ·  ${displayDate(event['at'] as int, withTime: true)}'),
          ),
      ])),
    ]);
  }
}

class Brand extends StatelessWidget {
  const Brand({super.key});

  @override
  Widget build(BuildContext context) => const Row(children: [
        IconBox(
            icon: Icons.school_outlined,
            background: Color(0xff36574c),
            color: gold),
        SizedBox(width: 10),
        Flexible(
            child:
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('Enrollment Services',
              style: TextStyle(
                  color: white,
                  fontSize: 16,
                  fontWeight: FontWeight.w700,
                  height: 1.25)),
          Text('Requirement Validator',
              style: TextStyle(color: Color(0xffbad1c5), fontSize: 11)),
        ])),
      ]);
}

class Panel extends StatelessWidget {
  const Panel({required this.child, this.padding = 21, super.key});
  final Widget child;
  final double padding;

  @override
  Widget build(BuildContext context) => Container(
        padding: EdgeInsets.all(padding),
        decoration: BoxDecoration(
            color: white,
            border: Border.all(color: border),
            borderRadius: BorderRadius.circular(13),
            boxShadow: const [
              BoxShadow(
                  color: Color(0x07172f27),
                  blurRadius: 13,
                  offset: Offset(0, 4))
            ]),
        child: child,
      );
}

class IconBox extends StatelessWidget {
  const IconBox(
      {required this.icon,
      this.background = const Color(0xffe7efe8),
      this.color = green,
      super.key});
  final IconData icon;
  final Color background;
  final Color color;

  @override
  Widget build(BuildContext context) => Container(
        width: 42,
        height: 42,
        alignment: Alignment.center,
        decoration: BoxDecoration(
            color: background, borderRadius: BorderRadius.circular(10)),
        child: Icon(icon, color: color, size: 21),
      );
}

class StatusTag extends StatelessWidget {
  const StatusTag({required this.text, required this.positive, super.key});
  final String text;
  final bool positive;

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
        decoration: BoxDecoration(
            color: positive ? const Color(0xffe7efe8) : const Color(0xfff7edda),
            borderRadius: BorderRadius.circular(20)),
        child: Text(text,
            style: TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w700,
                color: positive ? green : const Color(0xff765320))),
      );
}

class Message extends StatelessWidget {
  const Message({required this.text, this.danger = false, super.key});
  final String text;
  final bool danger;

  @override
  Widget build(BuildContext context) {
    final color = danger ? const Color(0xff754817) : green;
    return Semantics(
        liveRegion: true,
        child: Container(
          padding: const EdgeInsets.all(11),
          decoration: BoxDecoration(
              color: danger ? const Color(0xfffff3db) : const Color(0xffe8f4eb),
              borderRadius: BorderRadius.circular(8)),
          child: Row(children: [
            Icon(danger ? Icons.info_outline : Icons.check_circle_outline,
                color: color, size: 19),
            const SizedBox(width: 9),
            Expanded(
                child: Text(text,
                    style:
                        TextStyle(color: color, fontWeight: FontWeight.w600))),
          ]),
        ));
  }
}
