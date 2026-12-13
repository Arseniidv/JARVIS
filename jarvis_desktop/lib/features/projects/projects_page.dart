import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app/theme/app_theme.dart';
import '../../app/theme/design_tokens.dart';
import '../../core/providers.dart';
import '../../shared/components/jarvis_components.dart';
import '../../shared/components/page_frame.dart';

/// Projects — Project Intelligence: registered local repositories with
/// file index, architecture summary and text search.
class ProjectsPage extends ConsumerStatefulWidget {
  const ProjectsPage({super.key});

  @override
  ConsumerState<ProjectsPage> createState() => _ProjectsPageState();
}

class _ProjectsPageState extends ConsumerState<ProjectsPage> {
  String? _expandedId;
  String? _busyId;

  Future<void> _addProject() async {
    final nameCtrl = TextEditingController();
    final pathCtrl = TextEditingController();
    final result = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Подключить проект'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              controller: nameCtrl,
              decoration: const InputDecoration(
                labelText: 'Название',
                isDense: true,
              ),
            ),
            const SizedBox(height: JarvisSpace.sm),
            TextField(
              controller: pathCtrl,
              decoration: const InputDecoration(
                labelText: 'Путь к директории',
                hintText: '/Users/you/project',
                isDense: true,
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const Text('Отмена'),
          ),
          ElevatedButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            child: const Text('Добавить'),
          ),
        ],
      ),
    );
    if (result != true || !mounted) return;
    try {
      await createProject(
        ref,
        name: nameCtrl.text.trim(),
        path: pathCtrl.text.trim(),
      );
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Не удалось добавить: $e')),
        );
      }
    }
  }

  Future<void> _reindex(String id) async {
    setState(() => _busyId = id);
    try {
      await reindexProject(ref, id);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Ошибка индексации: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _busyId = null);
    }
  }

  Future<void> _delete(String id) async {
    try {
      await deleteProject(ref, id);
      if (_expandedId == id) setState(() => _expandedId = null);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Ошибка удаления: $e')),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final projects = ref.watch(projectsProvider);

    return JarvisPageFrame(
      title: 'Проекты',
      subtitle: 'Project Intelligence — понимание ваших кодовых баз',
      actions: [
        OutlinedButton.icon(
          onPressed: _addProject,
          icon: const Icon(Icons.add, size: 16),
          label: const Text('Подключить'),
        ),
      ],
      child: projects.when(
        loading: () => const JarvisLoadingView(label: 'Загрузка…'),
        error: (e, _) => JarvisErrorView(error: e),
        data: (items) {
          if (items.isEmpty) {
            return JarvisEmptyState(
              icon: Icons.folder_outlined,
              title: 'Нет подключённых проектов',
              subtitle:
                  'Подключите локальную директорию — JARVIS проиндексирует '
                  'структуру файлов, определит языки и зависимости и '
                  'сможет искать по коду.',
              action: OutlinedButton(
                onPressed: _addProject,
                child: const Text('Подключить проект'),
              ),
            );
          }
          return ListView.separated(
            padding: const EdgeInsets.all(JarvisSpace.xl),
            itemCount: items.length,
            separatorBuilder: (_, _) =>
                const SizedBox(height: JarvisSpace.sm),
            itemBuilder: (context, index) =>
                _projectCard(items[index] as Map<String, dynamic>),
          );
        },
      ),
    );
  }

  Widget _projectCard(Map<String, dynamic> project) {
    final id = '${project['id']}';
    final expanded = _expandedId == id;
    final busy = _busyId == id;
    final status = '${project['status']}';

    return JarvisPanel(
      padding: const EdgeInsets.all(JarvisSpace.md),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          InkWell(
            onTap: () => setState(() =>
                _expandedId = expanded ? null : id),
            child: Row(
              children: [
                const Icon(Icons.folder_outlined,
                    size: 18, color: AppTheme.textSecondary),
                const SizedBox(width: JarvisSpace.md),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '${project['name']}',
                        style: const TextStyle(
                          fontSize: 14,
                          fontWeight: FontWeight.w600,
                          color: AppTheme.textPrimary,
                        ),
                      ),
                      Text(
                        '${project['path']}',
                        style: const TextStyle(
                          fontSize: 11,
                          color: AppTheme.textMuted,
                        ),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ],
                  ),
                ),
                _statusChip(status),
                const SizedBox(width: JarvisSpace.sm),
                Text(
                  '${project['file_count'] ?? 0} файлов',
                  style: const TextStyle(
                      fontSize: 11, color: AppTheme.textMuted),
                ),
                IconButton(
                  tooltip: 'Переиндексировать',
                  icon: busy
                      ? const SizedBox(
                          height: 14,
                          width: 14,
                          child: CircularProgressIndicator(
                              strokeWidth: 2))
                      : const Icon(Icons.refresh, size: 16),
                  onPressed: busy ? null : () => _reindex(id),
                ),
                IconButton(
                  tooltip: 'Удалить',
                  icon: const Icon(Icons.delete_outline,
                      size: 16, color: AppTheme.error),
                  onPressed: () => _delete(id),
                ),
                Icon(expanded
                    ? Icons.expand_less
                    : Icons.expand_more,
                    size: 18, color: AppTheme.textMuted),
              ],
            ),
          ),
          if (project['error'] != null)
            Padding(
              padding: const EdgeInsets.only(top: JarvisSpace.xs),
              child: Text(
                'Ошибка индексации: ${project['error']}',
                style: const TextStyle(
                    fontSize: 12, color: AppTheme.error),
              ),
            ),
          if (expanded) _projectDetail(id),
        ],
      ),
    );
  }

  Widget _statusChip(String status) {
    final (color, label) = switch (status) {
      'ready' => (AppTheme.success, 'готов'),
      'indexing' => (AppTheme.warning, 'индексация'),
      'failed' => (AppTheme.error, 'ошибка'),
      _ => (AppTheme.textMuted, status),
    };
    return Container(
      padding: const EdgeInsets.symmetric(
          horizontal: JarvisSpace.sm, vertical: 2),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(JarvisRadius.sm),
        border: Border.all(color: color.withValues(alpha: 0.4)),
      ),
      child: Text(label,
          style: TextStyle(
              fontSize: 10,
              fontWeight: FontWeight.w600,
              color: color)),
    );
  }

  Widget _projectDetail(String projectId) {
    return _ProjectDetail(projectId: projectId);
  }
}

/// Expanded project view: analysis summary + file tree + search.
class _ProjectDetail extends ConsumerStatefulWidget {
  final String projectId;

  const _ProjectDetail({required this.projectId});

  @override
  ConsumerState<_ProjectDetail> createState() => _ProjectDetailState();
}

class _ProjectDetailState extends ConsumerState<_ProjectDetail> {
  Map<String, dynamic>? _analysis;
  List<dynamic> _treeFiles = const [];
  final _searchCtrl = TextEditingController();
  List<dynamic>? _searchResults;
  String? _searchError;
  bool _searching = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final results = await Future.wait([
        projectAnalysis(ref, widget.projectId),
        projectTree(ref, widget.projectId),
      ]);
      if (mounted) {
        setState(() {
          _analysis = results[0];
          _treeFiles = (results[1]['files'] as List?) ?? const [];
        });
      }
    } catch (_) {/* detail stays partially empty */}
  }

  Future<void> _search() async {
    final q = _searchCtrl.text.trim();
    if (q.isEmpty) return;
    setState(() {
      _searching = true;
      _searchError = null;
    });
    try {
      final result = await projectSearch(ref, widget.projectId, q);
      if (mounted) {
        setState(() => _searchResults = result['results'] as List?);
      }
    } catch (e) {
      if (mounted) setState(() => _searchError = '$e');
    } finally {
      if (mounted) setState(() => _searching = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(top: JarvisSpace.md),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (_analysis != null) _analysisBlock(_analysis!),
          const SizedBox(height: JarvisSpace.md),
          _searchBlock(),
          const SizedBox(height: JarvisSpace.md),
          _treeBlock(),
        ],
      ),
    );
  }

  Widget _analysisBlock(Map<String, dynamic> a) {
    final langs = (a['languages'] as Map?) ?? const {};
    final manifests = (a['manifests'] as List?) ?? const [];
    final entries = (a['entry_candidates'] as List?) ?? const [];
    return JarvisPanel(
      padding: const EdgeInsets.all(JarvisSpace.md),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('Анализ',
              style: TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.w600,
                  color: AppTheme.textSecondary)),
          const SizedBox(height: JarvisSpace.sm),
          Wrap(
            spacing: JarvisSpace.sm,
            runSpacing: JarvisSpace.xs,
            children: [
              for (final e in langs.entries.take(8))
                _chip('${e.key}: ${e.value}'),
            ],
          ),
          if (manifests.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: JarvisSpace.xs),
              child: Text(
                'Манифесты: ${manifests.map((m) => '${m['file']} (${m['ecosystem']})').join(', ')}',
                style: const TextStyle(
                    fontSize: 11, color: AppTheme.textMuted),
              ),
            ),
          if (entries.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: JarvisSpace.xs),
              child: Text(
                'Точки входа: ${entries.join(', ')}',
                style: const TextStyle(
                    fontSize: 11, color: AppTheme.textMuted),
              ),
            ),
        ],
      ),
    );
  }

  Widget _chip(String label) {
    return Container(
      padding: const EdgeInsets.symmetric(
          horizontal: JarvisSpace.sm, vertical: 2),
      decoration: BoxDecoration(
        color: AppTheme.surfaceSecondary,
        borderRadius: BorderRadius.circular(JarvisRadius.sm),
      ),
      child: Text(label,
          style: const TextStyle(
              fontSize: 11, color: AppTheme.textSecondary)),
    );
  }

  Widget _searchBlock() {
    return Row(
      children: [
        Expanded(
          child: TextField(
            controller: _searchCtrl,
            style: const TextStyle(fontSize: 13),
            decoration: const InputDecoration(
              hintText: 'Поиск по коду и именам файлов…',
              isDense: true,
            ),
            onSubmitted: (_) => _search(),
          ),
        ),
        const SizedBox(width: JarvisSpace.sm),
        OutlinedButton(
          onPressed: _searching ? null : _search,
          child: _searching
              ? const SizedBox(
                  height: 12,
                  width: 12,
                  child: CircularProgressIndicator(strokeWidth: 2))
              : const Text('Найти'),
        ),
      ],
    );
  }

  Widget _treeBlock() {
    Widget body;
    if (_searchError != null) {
      body = Text(
        'Ошибка поиска: $_searchError',
        style: const TextStyle(fontSize: 12, color: AppTheme.error),
      );
    } else if (_searchResults != null) {
      body = _searchResults!.isEmpty
          ? const Text('Ничего не найдено.',
              style: TextStyle(
                  fontSize: 12, color: AppTheme.textMuted))
          : Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                for (final r in _searchResults!.take(50))
                  _searchResultTile(r as Map<String, dynamic>),
              ],
            );
    } else {
      body = _treeFiles.isEmpty
          ? const Text('Файлы не проиндексированы.',
              style: TextStyle(
                  fontSize: 12, color: AppTheme.textMuted))
          : Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                for (final f in _treeFiles.take(200))
                  _fileTile(f as Map<String, dynamic>),
                if (_treeFiles.length > 200)
                  Padding(
                    padding: const EdgeInsets.only(top: JarvisSpace.xs),
                    child: Text(
                      '…и ещё ${_treeFiles.length - 200} файлов',
                      style: const TextStyle(
                          fontSize: 11, color: AppTheme.textMuted),
                    ),
                  ),
              ],
            );
    }
    return JarvisPanel(
      padding: const EdgeInsets.all(JarvisSpace.md),
      child: SizedBox(
        height: 320,
        child: SingleChildScrollView(child: body),
      ),
    );
  }

  Widget _fileTile(Map<String, dynamic> f) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 2),
      child: Row(
        children: [
          const Icon(Icons.insert_drive_file_outlined,
              size: 13, color: AppTheme.textMuted),
          const SizedBox(width: JarvisSpace.sm),
          Expanded(
            child: Text('${f['path']}',
                style: const TextStyle(
                    fontSize: 12, color: AppTheme.textSecondary),
                overflow: TextOverflow.ellipsis),
          ),
          Text('${f['lang']}',
              style: const TextStyle(
                  fontSize: 10, color: AppTheme.textMuted)),
        ],
      ),
    );
  }

  Widget _searchResultTile(Map<String, dynamic> r) {
    final isContent = r['kind'] == 'content';
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            '${r['path']}${isContent ? ':${r['line']}' : ''}',
            style: const TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w500,
                color: AppTheme.textPrimary),
          ),
          if (r['snippet'] != null)
            Text(
              '${r['snippet']}',
              style: const TextStyle(
                  fontSize: 11,
                  color: AppTheme.textMuted,
                  fontFamily: 'monospace'),
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
            ),
        ],
      ),
    );
  }
}
