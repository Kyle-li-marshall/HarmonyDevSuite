#!/usr/bin/env python3
"""
测试用例管理器 - Flask 后端服务
提供 HTTP API 用于前后端交互
"""
import json
import os
import shutil
import subprocess
import sys
import uuid
import zipfile
from datetime import datetime
from io import BytesIO
from pathlib import Path
from flask import Flask, request, jsonify, send_from_directory, send_file
from flask_cors import CORS
from werkzeug.utils import secure_filename

# 动态添加项目根目录到 sys.path
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from AutoTest.utils.path_utils import get_report_base_dir

app = Flask(__name__, static_folder='../frontend')
CORS(app)

UTF_8 = 'utf-8'

INVALID_FILENAME_CHARS = '/\\:*?"<>|'


def sanitize_filename(name: str) -> str:
    """将文件名中的非法字符替换为下划线，保留空格和中文"""
    for ch in INVALID_FILENAME_CHARS:
        name = name.replace(ch, '_')
    return name


TESTSET_ROOT = os.path.join(str(PROJECT_ROOT), 'tests', 'testset')
WORK_DIR = os.path.join(str(PROJECT_ROOT), 'AutoTest')

STANDARD_FIELDS = ['uuid', 'case_name', 'test_steps', 'manual_result', 'auto_result', 'analysis']
REQUIRED_FIELDS = ['case_name', 'test_steps']

def get_python_exe():
    """获取执行batch_execute.py应使用的Python路径
    
    优先使用AutoTestAgent conda环境中的Python（因为hypium_mcp等依赖装在那里），
    如果不存在则使用当前 sys.executable。
    """
    conda_env_dir = os.path.join(str(PROJECT_ROOT), '.conda')
    env_python = os.path.join(conda_env_dir, 'python.exe')
    
    if os.path.exists(env_python):
        return env_python
    
    conda_base = os.path.join(str(PROJECT_ROOT), '..', 'miniconda3', 'envs', 'AutoTestAgent', 'python.exe')
    conda_base = os.path.normpath(conda_base)
    
    if not os.path.exists(conda_base):
        conda_parent = os.path.dirname(sys.executable)
        conda_base = os.path.join(conda_parent, 'envs', 'AutoTestAgent', 'python.exe')
    
    if os.path.exists(conda_base):
        return conda_base
    
    return sys.executable

def load_config():
    """加载配置（固定路径）"""
    return {'testset_root': TESTSET_ROOT, 'work_dir': WORK_DIR}


def generate_uuid():
    """生成UUID"""
    return uuid.uuid4().hex


def load_jsonl_file(filepath):
    """加载JSONL文件并转换为列表"""
    items = []
    with open(filepath, 'r', encoding=UTF_8) as f:
        content = f.read()
        if content.startswith('\ufeff'):
            content = content[1:]
        for line in content.split('\n'):
            if line.strip():
                items.append(json.loads(line))
    return items


def convert_jsonl_to_json(testset_root, name, suffix):
    """将JSONL文件转换为JSON文件"""
    jsonl_path = os.path.join(testset_root, name + suffix + '.jsonl')
    json_path = os.path.join(testset_root, name + suffix + '.json')
    if os.path.exists(jsonl_path) and not os.path.exists(json_path):
        try:
            items = load_jsonl_file(jsonl_path)
            with open(json_path, 'w', encoding=UTF_8) as f:
                json.dump(items, f, ensure_ascii=False, indent=2)
            print(f'已转换: {jsonl_path} -> {json_path}')
        except Exception as e:
            print(f'转换失败: {jsonl_path}, {e}')


def load_categories(testset_root):
    """加载所有分类和用例（兼容.json和.jsonl格式）"""
    if not testset_root or not os.path.exists(testset_root):
        return {}
    
    categories = {}
    all_files = os.listdir(testset_root)
    
    # 收集所有分类名称（排除 _reports 文件）
    category_names = set()
    for f in all_files:
        if f.endswith('.json') and not f.endswith('_reports.json'):
            category_names.add(f[:-5])
        elif f.endswith('.jsonl') and not f.endswith('_reports.jsonl'):
            category_names.add(f[:-6])
    
    for name in category_names:
        # 自动转换 jsonl 到 json
        convert_jsonl_to_json(testset_root, name, '')
        convert_jsonl_to_json(testset_root, name, '_reports')
        
        # 优先读取 .json 文件
        filepath = os.path.join(testset_root, name + '.json')
        is_jsonl = False
        
        if not os.path.exists(filepath):
            filepath = os.path.join(testset_root, name + '.jsonl')
            is_jsonl = True
        
        if not os.path.exists(filepath):
            categories[name] = []
            continue
        
        try:
            content = open(filepath, 'r', encoding=UTF_8).read()
            if content.startswith('\ufeff'):
                content = content[1:]
            
            if is_jsonl:
                # JSONL格式：逐行解析
                data = []
                for line in content.split('\n'):
                    if line.strip():
                        data.append(json.loads(line))
            else:
                # JSON格式：整体解析
                data = json.loads(content)
            
            testcases = []
            if isinstance(data, list):
                for tc in data:
                    if not tc.get('uuid'):
                        tc['uuid'] = generate_uuid()
                    testcases.append(tc)
            categories[name] = testcases
        except Exception as e:
            categories[name] = []
    
    return categories


def save_category(testset_root, name, testcases):
    """保存分类用例"""
    if not testset_root:
        return False
    filepath = os.path.join(testset_root, name + '.json')
    exclude_fields = ['report_dir', 'start_time', 'end_time', 'duration_seconds', 'total_tokens']
    field_order = ['uuid', 'case_name', 'test_steps', 'manual_result', 'auto_result', 'analysis']
    cleaned = []
    for tc in testcases:
        if not tc.get('uuid'):
            tc['uuid'] = generate_uuid()
        # 按固定顺序构建
        item = {}
        for field in field_order:
            if field in tc:
                item[field] = tc[field]
        # 其他字段（排除 exclude_fields）
        for k, v in tc.items():
            if k not in field_order and k not in exclude_fields:
                item[k] = v
        cleaned.append(item)
    # 写入 JSON 数组格式（带缩进）
    with open(filepath, 'w', encoding=UTF_8) as f:
        json.dump(cleaned, f, ensure_ascii=False, indent=2)
    return True


def load_reports(testset_root, category):
    """加载执行报告（兼容新旧路径和.json/.jsonl格式）"""
    if not testset_root or not os.path.exists(testset_root):
        return {}
    
    # 自动转换 jsonl 到 json
    convert_jsonl_to_json(testset_root, category, '_reports')
    
    # 可能的文件路径（优先级：新路径json > 新路径jsonl > 旧路径json > 旧路径jsonl）
    candidates = [
        os.path.join(testset_root, category + '_reports.json'),
        os.path.join(testset_root, category + '_reports.jsonl'),
        os.path.join(testset_root, 'result', category + '_reports.json'),
        os.path.join(testset_root, 'result', category + '_reports.jsonl'),
    ]
    
    filepath = None
    is_jsonl = False
    for path in candidates:
        if os.path.exists(path):
            filepath = path
            is_jsonl = path.endswith('.jsonl')
            break
    
    if not filepath:
        return {}
    
    try:
        content = open(filepath, 'r', encoding=UTF_8).read()
        if content.startswith('\ufeff'):
            content = content[1:]
        
        reports_dict = {}
        
        if is_jsonl:
            # JSONL格式：逐行解析
            for line in content.split('\n'):
                if line.strip():
                    item = json.loads(line)
                    if 'uuid' in item:
                        reports_dict[item['uuid']] = item
        else:
            # JSON格式：整体解析
            data = json.loads(content)
            if isinstance(data, list):
                for item in data:
                    if 'uuid' in item:
                        reports_dict[item['uuid']] = item
            elif isinstance(data, dict):
                reports_dict = data
        
        return reports_dict
    except:
        return {}


def save_reports(testset_root, category, reports):
    """保存执行报告（JSON数组格式，与 json 同级）"""
    if not testset_root:
        return False
    filepath = os.path.join(testset_root, category + '_reports.json')
    data = list(reports.values())
    with open(filepath, 'w', encoding=UTF_8) as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return True


@app.route('/')
def index():
    """前端首页"""
    return send_from_directory(app.static_folder, 'index.html')


@app.route('/css/<path:filename>')
def css_files(filename):
    """CSS文件"""
    return send_from_directory(os.path.join(app.static_folder, 'css'), filename)


@app.route('/js/<path:filename>')
def js_files(filename):
    """JS文件"""
    return send_from_directory(os.path.join(app.static_folder, 'js'), filename)


@app.route('/static/<path:filename>')
def static_files(filename):
    """静态资源"""
    return send_from_directory(os.path.join(app.static_folder, 'static'), filename)


@app.route('/api/config', methods=['GET'])
def get_config():
    """获取配置"""
    return jsonify(load_config())


@app.route('/api/categories', methods=['GET'])
def get_categories():
    """获取所有分类"""
    config = load_config()
    categories = load_categories(config.get('testset_root', ''))
    return jsonify(categories)


@app.route('/api/categories', methods=['POST'])
def save_categories():
    """保存所有分类"""
    config = load_config()
    testset_root = config.get('testset_root', '')
    if not testset_root:
        return jsonify({'success': False, 'error': '未设置测试集目录'})
    
    categories = request.get_json()
    for name, testcases in categories.items():
        save_category(testset_root, name, testcases)
    return jsonify({'success': True})


@app.route('/api/category/<name>/testcases', methods=['POST'])
def save_category_testcases(name):
    """保存单个分类的用例"""
    config = load_config()
    testset_root = config.get('testset_root', '')
    if not testset_root:
        return jsonify({'success': False, 'error': '未设置测试集目录'})
    
    testcases = request.get_json()
    save_category(testset_root, name, testcases)
    return jsonify({'success': True})


@app.route('/api/category', methods=['POST'])
def create_category():
    """创建分类"""
    config = load_config()
    testset_root = config.get('testset_root', '')
    if not testset_root:
        return jsonify({'success': False, 'error': '未设置测试集目录'})
    
    data = request.get_json()
    name = data.get('name', '')
    if not name:
        return jsonify({'success': False, 'error': '分类名称不能为空'})
    
    filepath = os.path.join(testset_root, name + '.json')
    if os.path.exists(filepath):
        return jsonify({'success': False, 'error': '分类已存在'})
    
    with open(filepath, 'w', encoding=UTF_8) as f:
        f.write('')
    return jsonify({'success': True})


@app.route('/api/category/<name>', methods=['DELETE'])
def delete_category(name):
    """删除分类"""
    config = load_config()
    testset_root = config.get('testset_root', '')
    if not testset_root:
        return jsonify({'success': False, 'error': '未设置测试集目录'})
    
    filepath = os.path.join(testset_root, name + '.json')
    if not os.path.exists(filepath):
        return jsonify({'success': False, 'error': '分类不存在'})
    
    os.remove(filepath)
    return jsonify({'success': True})


@app.route('/api/category/<name>', methods=['PUT'])
def rename_category(name):
    """重命名分类"""
    config = load_config()
    testset_root = config.get('testset_root', '')
    if not testset_root:
        return jsonify({'success': False, 'error': '未设置测试集目录'})
    
    data = request.get_json()
    new_name = data.get('new_name', '')
    if not new_name:
        return jsonify({'success': False, 'error': '新名称不能为空'})
    
    old_path = os.path.join(testset_root, name + '.json')
    new_path = os.path.join(testset_root, new_name + '.json')
    
    if not os.path.exists(old_path):
        return jsonify({'success': False, 'error': '分类不存在'})
    if os.path.exists(new_path):
        return jsonify({'success': False, 'error': '新名称已存在'})
    
    os.rename(old_path, new_path)
    
    # 重命名新格式的报告文件（{name}_reports.json）
    old_reports_new = os.path.join(testset_root, name + '_reports.json')
    new_reports_new = os.path.join(testset_root, new_name + '_reports.json')
    if os.path.exists(old_reports_new):
        os.rename(old_reports_new, new_reports_new)
    
    # 兼容旧格式的报告文件（result/{name}_reports.json）
    old_reports_old = os.path.join(testset_root, 'result', name + '_reports.json')
    new_reports_old = os.path.join(testset_root, 'result', new_name + '_reports.json')
    if os.path.exists(old_reports_old):
        os.rename(old_reports_old, new_reports_old)
    
    return jsonify({'success': True})


@app.route('/api/reports/<category>', methods=['GET'])
def get_reports(category):
    """获取分类报告"""
    config = load_config()
    reports = load_reports(config.get('testset_root', ''), category)
    return jsonify(reports)


@app.route('/api/reports/<category>', methods=['POST'])
def save_reports_api(category):
    """保存分类报告"""
    config = load_config()
    testset_root = config.get('testset_root', '')
    if not testset_root:
        return jsonify({'success': False, 'error': '未设置测试集目录'})
    
    reports = request.get_json()
    save_reports(testset_root, category, reports)
    return jsonify({'success': True})


@app.route('/api/execute', methods=['POST'])
def execute_test():
    """执行测试"""
    config = load_config()
    work_dir = config.get('work_dir', '')
    testset_root = config.get('testset_root', '')
    
    if not work_dir:
        return jsonify({'success': False, 'error': 'AutoTest目录未设置'})
    if not testset_root:
        return jsonify({'success': False, 'error': '测试集目录未设置'})
    
    data = request.get_json()
    cases_to_execute = data.get('cases', [])
    
    if not cases_to_execute:
        return jsonify({'success': False, 'error': '没有可执行的用例'})
    
    # 生成任务目录时间戳
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    report_base = get_report_base_dir()
    task_base_dir = str(report_base / "batch_task" / f'task_{timestamp}')
    
    # 按分类分组用例
    category_groups = {}
    for case_data in cases_to_execute:
        category = case_data.get('category')
        if category not in category_groups:
            category_groups[category] = []
        category_groups[category].append(case_data.get('testcase'))
    
    results = []
    for category, testcases in category_groups.items():
        category_dir = os.path.join(task_base_dir, category)
        
        # 创建临时目录和临时用例文件
        temp_dir = os.path.join(testset_root, 'temp')
        os.makedirs(temp_dir, exist_ok=True)
        temp_file = os.path.join(temp_dir, f".temp_{category}_{timestamp}.jsonl")
        with open(temp_file, 'w', encoding=UTF_8) as f:
            for tc in testcases:
                f.write(json.dumps(tc, ensure_ascii=False, separators=(',', ':')) + '\n')
        
        script_path = os.path.join(os.path.dirname(__file__), 'batch_execute.py')
        
        if sys.platform == 'win32':
            python_exe = get_python_exe()
            subprocess.Popen([
                'cmd', '/k',
                python_exe, script_path,
                '--task-dir', category_dir,
                '--testcases', temp_file,
                '--category', category,
                '--work-dir', work_dir,
                '--testset-root', testset_root
            ], creationflags=subprocess.CREATE_NEW_CONSOLE)
            # 不等待执行完成，直接返回成功状态
            results.append({
                'uuid': None,
                'status': 'RUNNING',
                'report_dir': f"reports/batch_task/task_{timestamp}/{category}",
                'message': '执行已启动，请查看命令行窗口'
            })
        else:
            # Linux/macOS 等待执行完成并处理结果
            cmd = [
                sys.executable,
                script_path,
                '--task-dir', category_dir,
                '--testcases', temp_file,
                '--category', category,
                '--work-dir', work_dir,
                '--testset-root', testset_root
            ]
            
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600, cwd=work_dir)
                
                result_file = os.path.join(category_dir, 'task_results.jsonl')
                if os.path.exists(result_file):
                    content = open(result_file, 'r', encoding=UTF_8).read()
                    for line in content.split('\n'):
                        if line.strip():
                            try:
                                result = json.loads(line)
                                uuid = result.get('uuid', '')
                                case_name = result.get('case_name', '')
                                dirname = sanitize_filename(f"{uuid}_{case_name}") if uuid else sanitize_filename(f"_{case_name}")
                                relative_path = f"reports/batch_task/task_{timestamp}/{category}/{dirname}" if uuid else f"reports/batch_task/task_{timestamp}/{category}"
                                results.append({
                                    'uuid': uuid,
                                    'status': result.get('status', 'UNKNOWN'),
                                    'report_dir': relative_path,
                                    'duration_seconds': result.get('duration_seconds'),
'total_tokens': result.get('total_tokens')
                                })
                            except:
                                pass
                            
            except subprocess.TimeoutExpired:
                for tc in testcases:
                    dirname = sanitize_filename(f"{tc.get('uuid', '')}_{tc.get('case_name', '')}")
                    relative_path = f"reports/batch_task/task_{timestamp}/{category}/{dirname}"
                    results.append({
                        'uuid': tc.get('uuid'),
                        'status': 'FAIL',
                        'report_dir': relative_path,
                        'reason': '执行超时'
                    })
                if os.path.exists(temp_file):
                    os.remove(temp_file)
            except Exception as e:
                for tc in testcases:
                    dirname = sanitize_filename(f"{tc.get('uuid', '')}_{tc.get('case_name', '')}")
                    relative_path = f"reports/batch_task/task_{timestamp}/{category}/{dirname}"
                    results.append({
                        'uuid': tc.get('uuid'),
                        'status': 'FAIL',
                        'report_dir': relative_path,
                        'reason': str(e)
                    })
                if os.path.exists(temp_file):
                    os.remove(temp_file)
    
    # 更新用例的 auto_result 和保存 reports（仅在非 Windows 同步执行时）
    # Windows 异步执行时，batch_execute.py 会直接更新 jsonl 和 reports
    if sys.platform != 'win32' and results and results[0].get('uuid'):
        categories_data = load_categories(testset_root)
        
        # 只保存涉及的分类
        affected_categories = set()
        for result in results:
            uuid = result.get('uuid')
            if uuid:
                for cat_name, cat_testcases in categories_data.items():
                    for tc in cat_testcases:
                        if tc.get('uuid') == uuid:
                            tc['auto_result'] = result.get('status', 'UNKNOWN')
                            affected_categories.add(cat_name)
                            break
        
        # 只保存有变化的分类
        for cat_name in affected_categories:
            save_category(testset_root, cat_name, categories_data[cat_name])
        
        # 保存 report_dir 到 reports 文件
        for result in results:
            uuid = result.get('uuid')
            category = None
            for case_data in cases_to_execute:
                if case_data.get('testcase', {}).get('uuid') == uuid:
                    category = case_data.get('category')
                    break
            
            if category and uuid:
                existing_reports = load_reports(testset_root, category)
                existing_reports[uuid] = {
                    'uuid': uuid,
                    'report_dir': result.get('report_dir', ''),
                    'duration_seconds': result.get('duration_seconds'),
                    'total_tokens': result.get('total_tokens'),
                    'status': result.get('status', 'UNKNOWN')
                }
                save_reports(testset_root, category, existing_reports)
    
    return jsonify({'success': True, 'results': results, 'task_dir': task_base_dir})


@app.route('/api/open-path', methods=['POST'])
def open_path():
    """打开路径"""
    data = request.get_json()
    relative_path = data.get('path', '')
    
    config = load_config()
    work_dir = config.get('work_dir', '')
    if not work_dir:
        return jsonify({'success': False, 'error': 'work_dir未设置'})
    
    project_root = os.path.dirname(work_dir)
    absolute_path = os.path.normpath(os.path.join(project_root, relative_path))
    
    if not os.path.exists(absolute_path):
        return jsonify({'success': False, 'error': '路径不存在: ' + absolute_path})
    
    # 查找 .html 文件，用默认浏览器打开
    html_file = None
    if os.path.isdir(absolute_path):
        # 递归查找 .html
        html_files = []
        for root, dirs, files in os.walk(absolute_path):
            for f in files:
                if f.endswith('.html'):
                    html_files.append(os.path.join(root, f))
        
        if html_files:
            # 取最新的一个（按修改时间排序）
            html_files.sort(key=lambda x: os.path.getmtime(x), reverse=True)
            html_file = html_files[0]
    
    if html_file:
        # 用系统默认浏览器打开HTML
        if sys.platform == 'win32':
            os.startfile(html_file)
        elif sys.platform == 'darwin':
            subprocess.run(['open', html_file])
        else:
            subprocess.run(['xdg-open', html_file])
    else:
        # 没找到HTML，打开目录
        target_dir = absolute_path if os.path.isdir(absolute_path) else os.path.dirname(absolute_path)
        if sys.platform == 'win32':
            subprocess.Popen(['explorer', target_dir])
        elif sys.platform == 'darwin':
            subprocess.run(['open', target_dir])
        else:
            subprocess.run(['xdg-open', target_dir])
    
    return jsonify({'success': True})


@app.route('/api/check-temp-files', methods=['GET'])
def check_temp_files():
    """检查 temp 目录是否有残留文件"""
    config = load_config()
    testset_root = config.get('testset_root', '')
    if not testset_root:
        return jsonify({'success': False, 'error': 'testset_root未设置'})
    
    temp_dir = os.path.join(testset_root, 'temp')
    if not os.path.exists(temp_dir):
        return jsonify({'success': True, 'has_temp_files': False, 'files': []})
    
    temp_files = [f for f in os.listdir(temp_dir) if f.startswith('.temp_')]
    return jsonify({'success': True, 'has_temp_files': len(temp_files) > 0, 'files': temp_files, 'count': len(temp_files)})


@app.route('/api/clear-temp-files', methods=['POST'])
def clear_temp_files():
    """清理 temp 目录残留文件"""
    config = load_config()
    testset_root = config.get('testset_root', '')
    if not testset_root:
        return jsonify({'success': False, 'error': 'testset_root未设置'})
    
    temp_dir = os.path.join(testset_root, 'temp')
    if not os.path.exists(temp_dir):
        return jsonify({'success': True, 'cleared': 0})
    
    cleared = 0
    for f in os.listdir(temp_dir):
        if f.startswith('.temp_'):
            try:
                os.remove(os.path.join(temp_dir, f))
                cleared += 1
            except Exception as e:
                print(f'删除临时文件失败: {f}, {e}')
    
    return jsonify({'success': True, 'cleared': cleared})


@app.route('/api/reports/export', methods=['POST'])
def export_reports():
    """打包报告，直接返回文件流"""
    config = load_config()
    testset_root = config.get('testset_root', '')
    work_dir = config.get('work_dir', '')
    
    if not work_dir:
        return jsonify({'success': False, 'error': 'AutoTest目录未设置'})
    
    data = request.get_json()
    category = data.get('category', '')
    uuids = data.get('uuids', [])
    
    if not category:
        return jsonify({'success': False, 'error': '未指定分类'})
    
    reports = load_reports(testset_root, category)
    if not reports:
        return jsonify({'success': False, 'error': '该分类无报告数据'})
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    zip_filename = f"{category}_reports_{timestamp}.zip"
    
    project_root = os.path.dirname(os.path.normpath(work_dir))
    
    # 使用内存中的 BytesIO
    memory_zip = BytesIO()
    
    with zipfile.ZipFile(memory_zip, 'w', zipfile.ZIP_DEFLATED) as zf:
        count = 0
        for uuid_str, report_data in reports.items():
            if uuids and uuid_str not in uuids:
                continue
            
            report_dir = report_data.get('report_dir', '')
            if not report_dir:
                continue
            
            full_path = os.path.join(project_root, report_dir)
            if not os.path.exists(full_path):
                continue
            
            for root, dirs, files in os.walk(full_path):
                for file in files:
                    file_path = os.path.join(root, file)
                    arcname = os.path.relpath(file_path, project_root).replace('\\', '/')
                    zf.write(file_path, arcname)
            count += 1
        
        if count == 0:
            return jsonify({'success': False, 'error': '没有找到报告文件'})
    
    memory_zip.seek(0)
    
    return send_file(
        memory_zip,
        mimetype='application/zip',
        as_attachment=True,
        download_name=zip_filename
    )


@app.route('/api/reports/import', methods=['POST'])
def import_reports():
    """导入报告"""
    config = load_config()
    testset_root = config.get('testset_root', '')
    work_dir = config.get('work_dir', '')
    
    if not work_dir:
        return jsonify({'success': False, 'error': 'AutoTest目录未设置'})
    
    if 'file' not in request.files:
        return jsonify({'success': False, 'error': '未上传文件'})
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'success': False, 'error': '未选择文件'})
    
    if not file.filename.endswith('.zip'):
        return jsonify({'success': False, 'error': '只支持zip文件'})
    
    project_root = os.path.dirname(os.path.normpath(work_dir))
    
    temp_zip = os.path.join(testset_root, 'result', secure_filename(file.filename))
    try:
        file.save(temp_zip)
    except Exception as e:
        return jsonify({'success': False, 'error': f'保存文件失败: {str(e)}'})
    
    imported_uuids = {}
    updated_reports = {}
    
    try:
        with zipfile.ZipFile(temp_zip, 'r') as zf:
            for name in zf.namelist():
                if name.endswith('/'):
                    continue
                
                name = name.replace('\\', '/')
                
                target_path = os.path.join(project_root, name)
                parent_dir = os.path.dirname(target_path)
                
                try:
                    os.makedirs(parent_dir, exist_ok=True)
                    with zf.open(name) as src:
                        with open(target_path, 'wb') as dst:
                            dst.write(src.read())
                except Exception as e:
                    print(f'解压文件失败: {name}, {e}')
                    continue
                
                parts = name.split('/')
                task_idx = -1
                for i, part in enumerate(parts):
                    if part.startswith('task_'):
                        task_idx = i
                        break
                
                if task_idx >= 0 and len(parts) >= task_idx + 3:
                    category = parts[task_idx + 1]
                    dirname = parts[task_idx + 2]
                    uuid_str = dirname.split('_')[0] if '_' in dirname else dirname
                    
                    if category not in updated_reports:
                        updated_reports[category] = load_reports(testset_root, category)
                    
                    report_dir = '/'.join(parts[:task_idx + 3])
                    
                    if uuid_str not in updated_reports[category]:
                        updated_reports[category][uuid_str] = {
                            'uuid': uuid_str,
                            'report_dir': report_dir,
                            'status': 'IMPORTED'
                        }
                    else:
                        updated_reports[category][uuid_str]['report_dir'] = report_dir
                    
                    imported_uuids[uuid_str] = True
        
        for category, reports in updated_reports.items():
            try:
                save_reports(testset_root, category, reports)
            except Exception as e:
                print(f'保存 reports 失败: {category}, {e}')
        
    except zipfile.BadZipFile:
        return jsonify({'success': False, 'error': '无效的zip文件'})
    except Exception as e:
        return jsonify({'success': False, 'error': f'解压失败: {str(e)}'})
    finally:
        if os.path.exists(temp_zip):
            try:
                os.remove(temp_zip)
            except:
                pass
    
    return jsonify({
        'success': True,
        'imported_count': len(imported_uuids),
        'categories': list(updated_reports.keys())
    })


@app.route('/api/check-format', methods=['GET'])
def check_format():
    """检测测试集目录下所有分类的格式合规性"""
    config = load_config()
    testset_root = config.get('testset_root', '')
    if not testset_root or not os.path.exists(testset_root):
        return jsonify({'success': False, 'error': '测试集目录未设置'})
    
    categories_data = load_categories(testset_root)
    results = {}
    
    for name, testcases in categories_data.items():
        if not testcases:
            continue
        
        all_keys = set()
        for tc in testcases:
            all_keys.update(tc.keys())
        
        missing = [f for f in REQUIRED_FIELDS if f not in all_keys]
        extra = [f for f in all_keys if f not in STANDARD_FIELDS]
        is_standard = len(missing) == 0 and len(extra) == 0
        
        results[name] = {
            'is_standard': is_standard,
            'missing_fields': missing,
            'extra_fields': extra,
            'total_cases': len(testcases)
        }
    
    return jsonify({'success': True, 'categories': results})


@app.route('/api/convert-format', methods=['POST'])
def convert_format():
    """将指定分类转换为 testcase-manager 标准格式，丢弃非标字段"""
    config = load_config()
    testset_root = config.get('testset_root', '')
    if not testset_root or not os.path.exists(testset_root):
        return jsonify({'success': False, 'error': '测试集目录未设置'})
    
    data = request.get_json()
    categories_to_convert = data.get('categories', [])
    
    if not categories_to_convert:
        return jsonify({'success': False, 'error': '未指定要转换的分类'})
    
    categories_data = load_categories(testset_root)
    converted = []
    dropped_fields = set()
    
    for name in categories_to_convert:
        if name not in categories_data:
            continue
        
        testcases = categories_data[name]
        converted_testcases = []
        
        for tc in testcases:
            new_tc = {}
            
            if not tc.get('uuid'):
                new_tc['uuid'] = generate_uuid()
            else:
                new_tc['uuid'] = tc['uuid']
            
            for f in STANDARD_FIELDS[1:]:
                new_tc[f] = tc.get(f, '')
            
            for k in tc.keys():
                if k not in STANDARD_FIELDS:
                    dropped_fields.add(k)
            
            converted_testcases.append(new_tc)
        
        save_category(testset_root, name, converted_testcases)
        converted.append(name)
    
    return jsonify({'success': True, 'converted': converted, 'dropped_fields': list(dropped_fields)})


@app.route('/api/import-batch-json', methods=['POST'])
def import_batch_json():
    """导入 batch_execute_cases.py 格式的 JSON 文件"""
    config = load_config()
    testset_root = config.get('testset_root', '')
    if not testset_root or not os.path.exists(testset_root):
        return jsonify({'success': False, 'error': '测试集目录未设置'})
    
    if 'file' not in request.files:
        category_name = request.form.get('category', '')
        if not category_name:
            return jsonify({'success': False, 'error': '未提供文件或分类名'})
        return jsonify({'success': False, 'error': '未上传文件'})
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'success': False, 'error': '未选择文件'})
    
    if not file.filename.endswith('.json'):
        return jsonify({'success': False, 'error': '只支持.json文件'})
    
    category_name = request.form.get('category', '')
    if not category_name:
        category_name = secure_filename(os.path.splitext(file.filename)[0])
    
    try:
        content = file.read().decode(UTF_8)
        if content.startswith('\ufeff'):
            content = content[1:]
        batch_data = json.loads(content)
    except Exception as e:
        return jsonify({'success': False, 'error': f'解析JSON失败: {str(e)}'})
    
    if not isinstance(batch_data, list):
        batch_data = [batch_data]
    
    converted_testcases = []
    skipped = 0
    for tc in batch_data:
        if not tc.get('case_name') or not tc.get('test_steps'):
            skipped += 1
            continue
        converted_testcases.append({
            'uuid': generate_uuid(),
            'case_name': tc.get('case_name', ''),
            'test_steps': tc.get('test_steps', ''),
            'manual_result': '',
            'auto_result': '',
            'analysis': ''
        })
    
    if len(converted_testcases) == 0:
        return jsonify({'success': False, 'error': f'无有效用例可导入（共{len(batch_data)}条，跳过{skipped}条，需包含case_name和test_steps）'})
    
    filepath = os.path.join(testset_root, category_name + '.json')
    if os.path.exists(filepath):
        existing = load_categories(testset_root).get(category_name, [])
        existing.extend(converted_testcases)
        save_category(testset_root, category_name, existing)
        imported_count = len(converted_testcases)
        is_new = False
    else:
        save_category(testset_root, category_name, converted_testcases)
        imported_count = len(converted_testcases)
        is_new = True
    
    return jsonify({
        'success': True,
        'category': category_name,
        'imported_count': imported_count,
        'skipped_count': skipped,
        'is_new_category': is_new
    })


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5001, debug=True)