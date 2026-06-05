/**
 * 主应用逻辑
 */

let config = { testset_root: '', work_dir: '' };
let categories = {};
let currentCategory = '';
let testcases = [];
let selectedUuids = new Set();
let currentPage = 1;
let pageSize = 10;
let judgeFilter = [];  // 判定结果筛选（多选数组）
let manualFilter = [];  // 人工结果筛选（多选数组）
let autoFilter = [];    // 自动结果筛选（多选数组）

let editUuid = null;

async function init() {
    config = await Api.getConfig();
    document.getElementById('testsetRoot').textContent = config.testset_root || '未设置';
    
    if (config.testset_root) {
        await loadCategories();
    }
}

async function loadCategories() {
    categories = await Api.getCategories();
    renderCategoryList();
    
    // 从localStorage读取上次选中的分类
    const savedCategory = localStorage.getItem('selectedCategory');
    const categoryKeys = Object.keys(categories).sort();
    
    if (categoryKeys.length > 0) {
        // 检查保存的分类是否存在
        if (savedCategory && categories[savedCategory]) {
            await selectCategory(savedCategory);
        } else {
            // 默认选中第一个分类
            await selectCategory(categoryKeys[0]);
        }
    }
    
    await checkFormatAndPrompt();
}

async function checkFormatAndPrompt() {
    try {
        const result = await Api.checkFormat();
        if (!result.success) return;
        
        const nonStandard = [];
        for (const [name, info] of Object.entries(result.categories)) {
            if (!info.is_standard) {
                nonStandard.push({
                    name,
                    missing: info.missing_fields,
                    extra: info.extra_fields,
                    total: info.total_cases
                });
            }
        }
        
        if (nonStandard.length === 0) return;
        
        const messages = nonStandard.map(c => {
            let msg = `「${c.name}」(${c.total}条)`;
            msg += ` 缺少字段: ${c.missing.length > 0 ? c.missing.join(', ') : '无'}`;
            msg += `，多余字段: ${c.extra.length > 0 ? c.extra.join(', ') : '无'}`;
            return msg;
        }).join('\n');
        
        if (!await showConfirm(`以下分类格式不标准:\n${messages}\n\n是否转换为标准格式（非标字段将被丢弃）？`)) return;
        
        const categoriesToConvert = nonStandard.map(c => c.name);
        const convertResult = await Api.convertFormat(categoriesToConvert);
        
        if (convertResult.success) {
            let toastMsg = `已转换: ${convertResult.converted.join(', ')}`;
            if (convertResult.dropped_fields && convertResult.dropped_fields.length > 0) {
                toastMsg += ` (丢弃字段: ${convertResult.dropped_fields.join(', ')})`;
            }
            showToast(toastMsg, 'success');
            await loadCategories();
        } else {
            showToast(convertResult.error || '转换失败', 'error');
        }
    } catch (e) {
        console.error('格式检测失败:', e);
    }
}

function renderCategoryList() {
    const container = document.getElementById('categoryList');
    container.innerHTML = '';
    
    Object.keys(categories).sort().forEach(name => {
        const count = categories[name].length;
        const div = document.createElement('div');
        div.className = 'category-item' + (name === currentCategory ? ' active' : '');
        div.innerHTML = `
            <span class="category-name">${name}</span>
            <span class="category-count">${count}</span>
        `;
        div.onclick = () => selectCategory(name);
        container.appendChild(div);
    });
}

async function selectCategory(name) {
    currentCategory = name;
    testcases = categories[name] || [];
    selectedUuids.clear();
    judgeFilter = [];  // 切换分类时重置筛选
    manualFilter = [];
    autoFilter = [];
    currentPage = 1;   // 重置页码
    updateAllFilterIcons();  // 更新所有筛选图标状态
    initAllFilterCheckbox();  // 重置所有 checkbox
    
    // 保存到localStorage
    localStorage.setItem('selectedCategory', name);
    
    // 加载 reports 数据
    const reports = await Api.getReports(name);
    testcases = testcases.map(tc => ({
        ...tc,
        report_dir: reports[tc.uuid]?.report_dir || '',
        start_time: reports[tc.uuid]?.start_time || '',
        end_time: reports[tc.uuid]?.end_time || '',
        // duration_seconds、total_tokens 从 jsonl 读取，优先用 jsonl
        duration_seconds: tc.duration_seconds || reports[tc.uuid]?.duration_seconds || '',
        total_tokens: tc.total_tokens || reports[tc.uuid]?.total_tokens || ''
    }));
    
    renderCategoryList();
    renderTestcaseTable();
    updateToolbar();
    updateStats();
}

function updateToolbar() {
    const hasCategory = currentCategory !== '';
    document.getElementById('btnAdd').disabled = !hasCategory;
    document.getElementById('btnExecuteCategory').disabled = !hasCategory;
    document.getElementById('btnExport').disabled = !hasCategory;
    
    const btnExecuteCases = document.getElementById('btnExecuteCases');
    btnExecuteCases.disabled = selectedUuids.size === 0;
    btnExecuteCases.textContent = selectedUuids.size > 0 
        ? `▶ 执行选中用例 (${selectedUuids.size})` 
        : '▶ 执行选中用例';
    
    const toolbarStats = document.getElementById('toolbarStats');
    toolbarStats.classList.toggle('hidden', !hasCategory);
    if (hasCategory) {
        document.getElementById('statTotal').textContent = testcases.length;
    }
}

function applyFilters(testcases) {
    let filtered = testcases;
    if (judgeFilter.length > 0) {
        filtered = filtered.filter(tc => {
            const judge = getJudgeResult(tc.manual_result, tc.auto_result);
            return judgeFilter.includes(judge.text);
        });
    }
    if (manualFilter.length > 0) {
        filtered = filtered.filter(tc => manualFilter.includes(tc.manual_result || ''));
    }
    if (autoFilter.length > 0) {
        filtered = filtered.filter(tc => autoFilter.includes(tc.auto_result || ''));
    }
    return filtered;
}

function updateStats() {
    const filteredTestcases = applyFilters(testcases);
    
    const total = filteredTestcases.length || 1;
    const accurate = filteredTestcases.filter(t => t.manual_result && t.auto_result && t.manual_result === t.auto_result).length;
    const missed = filteredTestcases.filter(t => t.manual_result === 'FAIL' && t.auto_result === 'PASS').length;
    const falseAlarm = filteredTestcases.filter(t => t.manual_result === 'PASS' && t.auto_result === 'FAIL').length;
    
    const accuratePercent = (accurate / total * 100).toFixed(2);
    const missedPercent = (missed / total * 100).toFixed(2);
    const falseAlarmPercent = (falseAlarm / total * 100).toFixed(2);
    
    document.getElementById('statAccurate').textContent = `${accurate} (${accuratePercent}%)`;
    document.getElementById('statMissed').textContent = `${missed} (${missedPercent}%)`;
    document.getElementById('statFalseAlarm').textContent = `${falseAlarm} (${falseAlarmPercent}%)`;
}

function renderTestcaseTable() {
    const filteredTestcases = applyFilters(testcases);
    
    const start = (currentPage - 1) * pageSize;
    const end = start + pageSize;
    const pageData = filteredTestcases.slice(start, end);
    
    const tbody = document.getElementById('testcaseBody');
    tbody.innerHTML = '';
    
    pageData.forEach((tc, idx) => {
        const globalIdx = filteredTestcases.indexOf(tc);  // 使用原始索引
        const tr = document.createElement('tr');
        
        const judge = getJudgeResult(tc.manual_result, tc.auto_result);
        const manualTag = getResultTag(tc.manual_result);
        const autoTag = getResultTag(tc.auto_result);
        
        tr.innerHTML = `
            <td><input type="checkbox" data-uuid="${tc.uuid}" ${selectedUuids.has(tc.uuid) ? 'checked' : ''} onchange="toggleSelect('${tc.uuid}')"></td>
            <td>${globalIdx + 1}</td>
            <td>
                <div class="case-cell">
                    <div class="uuid-row">${tc.uuid}</div>
                    <div class="name-row">${escapeHtml(tc.case_name || '')}</div>
                </div>
            </td>
            <td><div class="test-steps">${escapeHtml(tc.test_steps || '')}</div></td>
            <td><select class="${getSelectClass(tc.manual_result)}" data-uuid="${tc.uuid}" data-field="manual_result" onchange="updateField('${tc.uuid}', 'manual_result', this.value)">
                <option value="" ${!tc.manual_result ? 'selected' : ''}>-</option>
                <option value="PASS" ${tc.manual_result === 'PASS' ? 'selected' : ''}>PASS</option>
                <option value="FAIL" ${tc.manual_result === 'FAIL' ? 'selected' : ''}>FAIL</option>
            </select></td>
            <td><select class="${getSelectClass(tc.auto_result)}" data-uuid="${tc.uuid}" data-field="auto_result" onchange="updateField('${tc.uuid}', 'auto_result', this.value)">
                <option value="" ${!tc.auto_result ? 'selected' : ''}>-</option>
                <option value="PASS" ${tc.auto_result === 'PASS' ? 'selected' : ''}>PASS</option>
                <option value="FAIL" ${tc.auto_result === 'FAIL' ? 'selected' : ''}>FAIL</option>
                <option value="UNKNOWN" ${tc.auto_result === 'UNKNOWN' ? 'selected' : ''}>UNKNOWN</option>
            </select></td>
            <td>${judge.text ? `<span class="result-tag ${judge.type}">${judge.text}</span>` : ''}</td>
            <td>${formatTime(tc.start_time)}</td>
            <td>${formatTime(tc.end_time)}</td>
            <td>${tc.duration_seconds || ''}</td>
            <td>${formatTokens(tc.total_tokens)}</td>
            <td><textarea class="inline-textarea" data-uuid="${tc.uuid}" data-field="analysis" onchange="updateField('${tc.uuid}', 'analysis', this.value); autoResizeTextarea(this)">${escapeHtml(tc.analysis || '')}</textarea></td>
            <td>
                <button class="action-btn" onclick="editTestcase('${tc.uuid}')">编辑</button>
                <button class="action-btn danger" onclick="deleteTestcase(${idx})">删除</button>
                ${tc.report_dir ? `<button class="action-btn success" onclick="openReport('${tc.report_dir}')">报告</button>` : ''}
            </td>
        `;
        tr.onclick = (e) => handleRowClick(e, tc.uuid);
        tbody.appendChild(tr);
    });
    
    updatePagination();
    updateTableToolbar();
    updateSelectAllState();
    resizeAllAnalysisTextareas();
}

function updatePagination() {
    const filteredTestcases = applyFilters(testcases);
    
    const total = filteredTestcases.length;
    const totalPages = Math.ceil(total / pageSize) || 1;
    
    document.getElementById('paginationTotal').textContent = total;
    
    document.getElementById('btnFirst').disabled = currentPage <= 1;
    document.getElementById('btnPrev').disabled = currentPage <= 1;
    document.getElementById('btnNext').disabled = currentPage >= totalPages;
    document.getElementById('btnLast').disabled = currentPage >= totalPages;
    
    // 渲染页码数字
    renderPageNumbers(totalPages);
}

function renderPageNumbers(totalPages) {
    const container = document.getElementById('pageNumbers');
    container.innerHTML = '';
    
    // 计算显示的页码范围（最多显示7个）
    let start = Math.max(1, currentPage - 3);
    let end = Math.min(totalPages, start + 6);
    
    // 调整起始位置确保显示足够的页码
    if (end - start < 6) {
        start = Math.max(1, end - 6);
    }
    
    // 第一页和省略号
    if (start > 1) {
        container.appendChild(createPageBtn(1));
        if (start > 2) {
            const ellipsis = document.createElement('span');
            ellipsis.textContent = '...';
            ellipsis.className = 'page-ellipsis';
            container.appendChild(ellipsis);
        }
    }
    
    // 中间页码
    for (let i = start; i <= end; i++) {
        container.appendChild(createPageBtn(i));
    }
    
    // 省略号和最后一页
    if (end < totalPages) {
        if (end < totalPages - 1) {
            const ellipsis = document.createElement('span');
            ellipsis.textContent = '...';
            ellipsis.className = 'page-ellipsis';
            container.appendChild(ellipsis);
        }
        container.appendChild(createPageBtn(totalPages));
    }
}

function createPageBtn(page) {
    const btn = document.createElement('button');
    btn.textContent = page;
    btn.className = page === currentPage ? 'page-btn active' : 'page-btn';
    btn.onclick = () => goToPage(page);
    return btn;
}

function goToPage(page) {
    currentPage = page;
    renderTestcaseTable();
    updateToolbar();
}

function firstPage() {
    currentPage = 1;
    renderTestcaseTable();
    updateToolbar();
}

function lastPage() {
    // 根据判定结果筛选计算总页数（多选）
    let filteredTestcases = testcases;
    if (judgeFilter.length > 0) {
        filteredTestcases = testcases.filter(tc => {
            const judge = getJudgeResult(tc.manual_result, tc.auto_result);
            return judgeFilter.includes(judge.text);
        });
    }
    const totalPages = Math.ceil(filteredTestcases.length / pageSize) || 1;
    currentPage = totalPages;
    renderTestcaseTable();
    updateToolbar();
}

function toggleFilterPanel(e, type) {
    e.stopPropagation();
    const panel = document.getElementById(type + 'FilterPanel');
    panel.classList.toggle('hidden');
}

function confirmFilter(type) {
    if (type === 'judge') {
        judgeFilter = [];
        if (document.getElementById('filterAccurate').checked) judgeFilter.push('准确');
        if (document.getElementById('filterFalseAlarm').checked) judgeFilter.push('误报');
        if (document.getElementById('filterMissed').checked) judgeFilter.push('漏报');
    } else if (type === 'manual') {
        manualFilter = [];
        if (document.getElementById('filterManualPass').checked) manualFilter.push('PASS');
        if (document.getElementById('filterManualFail').checked) manualFilter.push('FAIL');
        if (document.getElementById('filterManualNone').checked) manualFilter.push('');
    } else if (type === 'auto') {
        autoFilter = [];
        if (document.getElementById('filterAutoPass').checked) autoFilter.push('PASS');
        if (document.getElementById('filterAutoFail').checked) autoFilter.push('FAIL');
        if (document.getElementById('filterAutoUnknown').checked) autoFilter.push('UNKNOWN');
        if (document.getElementById('filterAutoNone').checked) autoFilter.push('');
    }
    
    currentPage = 1;
    updateAllFilterIcons();
    renderTestcaseTable();
    updateStats();
    
    document.getElementById(type + 'FilterPanel').classList.add('hidden');
}

function resetFilter(type) {
    if (type === 'judge') {
        document.getElementById('filterAccurate').checked = false;
        document.getElementById('filterFalseAlarm').checked = false;
        document.getElementById('filterMissed').checked = false;
        judgeFilter = [];
    } else if (type === 'manual') {
        document.getElementById('filterManualPass').checked = false;
        document.getElementById('filterManualFail').checked = false;
        document.getElementById('filterManualNone').checked = false;
        manualFilter = [];
    } else if (type === 'auto') {
        document.getElementById('filterAutoPass').checked = false;
        document.getElementById('filterAutoFail').checked = false;
        document.getElementById('filterAutoUnknown').checked = false;
        document.getElementById('filterAutoNone').checked = false;
        autoFilter = [];
    }
    
    currentPage = 1;
    updateAllFilterIcons();
    renderTestcaseTable();
    updateStats();
    
    document.getElementById(type + 'FilterPanel').classList.add('hidden');
}

function updateAllFilterIcons() {
    const types = ['judge', 'manual', 'auto'];
    types.forEach(type => {
        const icon = document.getElementById(type + 'FilterIcon');
        if (!icon) return;
        const filter = type === 'judge' ? judgeFilter : type === 'manual' ? manualFilter : autoFilter;
        if (filter.length > 0) {
            icon.classList.add('active');
        } else {
            icon.classList.remove('active');
        }
    });
}

function initAllFilterCheckbox() {
    // judge
    document.getElementById('filterAccurate').checked = judgeFilter.includes('准确');
    document.getElementById('filterFalseAlarm').checked = judgeFilter.includes('误报');
    document.getElementById('filterMissed').checked = judgeFilter.includes('漏报');
    // manual
    document.getElementById('filterManualPass').checked = manualFilter.includes('PASS');
    document.getElementById('filterManualFail').checked = manualFilter.includes('FAIL');
    document.getElementById('filterManualNone').checked = manualFilter.includes('');
    // auto
    document.getElementById('filterAutoPass').checked = autoFilter.includes('PASS');
    document.getElementById('filterAutoFail').checked = autoFilter.includes('FAIL');
    document.getElementById('filterAutoUnknown').checked = autoFilter.includes('UNKNOWN');
    document.getElementById('filterAutoNone').checked = autoFilter.includes('');
}

document.addEventListener('click', function(e) {
    const panels = ['judgeFilterPanel', 'manualFilterPanel', 'autoFilterPanel'];
    panels.forEach(panelId => {
        const panel = document.getElementById(panelId);
        if (panel && !panel.classList.contains('hidden')) {
            const filter = panel.closest('.th-filter');
            if (filter && !filter.contains(e.target)) {
                panel.classList.add('hidden');
            }
        }
    });
});

function firstPage() {
    currentPage = 1;
    loadTestcases();
    updateToolbar();
}

function lastPage() {
    currentPage = totalPages;
    loadTestcases();
    updateToolbar();
}

function updateTableToolbar() {
    document.getElementById('btnDeleteSelected').disabled = selectedUuids.size === 0;
    document.getElementById('btnUpdateResult').disabled = selectedUuids.size === 0;
}

function getResultTag(result) {
    if (result === 'PASS') return '<span class="result-tag tag-pass">PASS</span>';
    if (result === 'FAIL') return '<span class="result-tag tag-fail">FAIL</span>';
    return '<span class="result-tag tag-info">未确认</span>';
}

function getSelectClass(result) {
    if (result === 'PASS') return 'inline-select select-pass';
    if (result === 'FAIL') return 'inline-select select-fail';
    if (result === 'UNKNOWN') return 'inline-select select-unknown';
    return 'inline-select';
}

function getJudgeResult(manual, auto) {
    if (!manual || !auto) return { text: '', type: 'tag-info' };
    if (manual === 'FAIL' && auto === 'PASS') return { text: '漏报', type: 'tag-danger' };
    if (manual === 'PASS' && auto === 'FAIL') return { text: '误报', type: 'tag-warning' };
    if (manual === auto) return { text: '准确', type: 'tag-success' };
    return { text: '', type: 'tag-info' };
}

function autoResizeTextarea(el) {
    const parentRow = el.closest('tr');
    const rowHeight = parentRow ? parentRow.offsetHeight : 80;
    el.style.height = 'auto';
    const contentHeight = el.scrollHeight;
    const maxHeight = rowHeight - 16;
    el.style.height = Math.min(Math.max(contentHeight, 28), maxHeight) + 'px';
}

function resizeAllAnalysisTextareas() {
    document.querySelectorAll('.inline-textarea[data-field="analysis"]').forEach(autoResizeTextarea);
}

function formatTokens(tokens) {
    if (!tokens) return '';
    if (tokens >= 10000) return (tokens / 1000).toFixed(1) + 'k';
    return tokens;
}

function formatTime(timeStr) {
    if (!timeStr) return '';
    // ISO 格式 "2026-04-27T12:22:41.395564" -> "2026-04-27 12:22:41"
    if (timeStr.includes('T')) {
        return timeStr.split('T')[0] + ' ' + timeStr.split('T')[1].split('.')[0];
    }
    return timeStr;
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function handleRowClick(e, uuid) {
    // 排除点击复选框、按钮、textarea、select、input等可交互元素
    const target = e.target;
    const isInteractive = target.tagName === 'INPUT' || 
                          target.tagName === 'BUTTON' || 
                          target.tagName === 'TEXTAREA' || 
                          target.tagName === 'SELECT' ||
                          target.tagName === 'A' ||
                          target.closest('button') ||
                          target.closest('a') ||
                          target.closest('textarea');
    
    if (!isInteractive) {
        toggleSelect(uuid);
        // 更新复选框状态
        const checkbox = e.currentTarget.querySelector('input[type="checkbox"]');
        if (checkbox) {
            checkbox.checked = selectedUuids.has(uuid);
        }
    }
}

async function updateField(uuid, field, value) {
    const tc = testcases.find(t => t.uuid === uuid);
    if (!tc) return;
    
    tc[field] = value;
    categories[currentCategory] = testcases;
    
    // 自动保存
    await Api.saveCategoryTestcases(currentCategory, testcases);
    
    // 更新判定结果列和统计
    renderTestcaseTable();
    updateStats();
}

function toggleSelect(uuid) {
    if (selectedUuids.has(uuid)) {
        selectedUuids.delete(uuid);
    } else {
        selectedUuids.add(uuid);
    }
    updateToolbar();
    updateTableToolbar();
    updateSelectAllState();
}

function updateSelectAllState() {
    const start = (currentPage - 1) * pageSize;
    const end = start + pageSize;
    const pageData = testcases.slice(start, end);
    
    const pageUuids = pageData.map(tc => tc.uuid);
    const selectedCount = pageUuids.filter(uuid => selectedUuids.has(uuid)).length;
    
    const selectAllCheckbox = document.getElementById('selectAll');
    const total = pageUuids.length;
    
    if (selectedCount === 0) {
        selectAllCheckbox.checked = false;
        selectAllCheckbox.indeterminate = false;
    } else if (selectedCount === total) {
        selectAllCheckbox.checked = true;
        selectAllCheckbox.indeterminate = false;
    } else {
        selectAllCheckbox.checked = false;
        selectAllCheckbox.indeterminate = true;
    }
}

function toggleSelectAll() {
    const checked = document.getElementById('selectAll').checked;
    const checkboxes = document.querySelectorAll('#testcaseBody input[type="checkbox"]');
    checkboxes.forEach(cb => {
        const uuid = cb.dataset.uuid;
        if (checked) {
            selectedUuids.add(uuid);
        } else {
            selectedUuids.delete(uuid);
        }
        cb.checked = checked;
    });
    updateToolbar();
    updateTableToolbar();
    updateSelectAllState();
}

function prevPage() {
    if (currentPage > 1) {
        currentPage--;
        renderTestcaseTable();
        updateToolbar();
    }
}

function nextPage() {
    // 根据判定结果筛选计算总页数（多选）
    let filteredTestcases = testcases;
    if (judgeFilter.length > 0) {
        filteredTestcases = testcases.filter(tc => {
            const judge = getJudgeResult(tc.manual_result, tc.auto_result);
            return judgeFilter.includes(judge.text);
        });
    }
    const totalPages = Math.ceil(filteredTestcases.length / pageSize) || 1;
    
    if (currentPage < totalPages) {
        currentPage++;
        renderTestcaseTable();
        updateToolbar();
    }
}

function jumpPage() {
    const target = parseInt(document.getElementById('pageJump').value);
    // 根据判定结果筛选计算总页数
    let filteredTestcases = testcases;
    if (judgeFilter.length > 0) {
        filteredTestcases = testcases.filter(tc => {
            const judge = getJudgeResult(tc.manual_result, tc.auto_result);
            return judgeFilter.includes(judge.text);
        });
    }
    const totalPages = Math.ceil(filteredTestcases.length / pageSize) || 1;
    
    if (target >= 1 && target <= totalPages) {
        currentPage = target;
        renderTestcaseTable();
    }
}

function changePageSize() {
    pageSize = parseInt(document.getElementById('pageSize').value);
    currentPage = 1;
    renderTestcaseTable();
    updateToolbar();
}

function addTestcase() {
    document.getElementById('addCaseName').value = '';
    document.getElementById('addTestSteps').value = '';
    document.getElementById('addDialog').classList.remove('hidden');
}

function closeAddDialog() {
    document.getElementById('addDialog').classList.add('hidden');
}

async function submitAddTestcase(e) {
    e.preventDefault();
    
    const caseName = document.getElementById('addCaseName').value.trim();
    const testSteps = document.getElementById('addTestSteps').value.trim();
    
    if (!caseName || !testSteps) {
        showToast('请填写完整信息', 'warning');
        return;
    }
    
    const testcase = {
        uuid: generateUUID(),
        case_name: caseName,
        test_steps: testSteps,
        manual_result: '',
        auto_result: '',
        analysis: ''
    };
    
    testcases.push(testcase);
    categories[currentCategory] = testcases;
    
    const result = await Api.saveCategoryTestcases(currentCategory, testcases);
    if (result.success) {
        currentPage = Math.ceil(testcases.length / pageSize);
        renderTestcaseTable();
        renderCategoryList();
        updateStats();
        closeAddDialog();
        showToast('用例添加成功', 'success');
    } else {
        showToast('保存失败', 'error');
    }
}

function generateUUID() {
    return 'xxxxxxxxxxxx4xxxyxxxxxxxxxxxxxxx'.replace(/[xy]/g, function(c) {
        const r = Math.random() * 16 | 0;
        const v = c === 'x' ? r : (r & 0x3 | 0x8);
        return v.toString(16);
    });
}

function editTestcase(uuid) {
    editUuid = uuid;
    const tc = testcases.find(t => t.uuid === uuid);
    if (!tc) return;
    
    document.getElementById('editCaseName').value = tc.case_name || '';
    document.getElementById('editTestSteps').value = tc.test_steps || '';
    document.getElementById('editAnalysis').value = tc.analysis || '';
    
    const manualResult = tc.manual_result || '';
    if (manualResult === '') {
        document.getElementById('editManualResultNone').checked = true;
    } else if (manualResult === 'PASS') {
        document.getElementById('editManualResultPass').checked = true;
    } else if (manualResult === 'FAIL') {
        document.getElementById('editManualResultFail').checked = true;
    }
    
    const autoResult = tc.auto_result || '';
    if (autoResult === '') {
        document.getElementById('editAutoResultNone').checked = true;
    } else if (autoResult === 'PASS') {
        document.getElementById('editAutoResultPass').checked = true;
    } else if (autoResult === 'FAIL') {
        document.getElementById('editAutoResultFail').checked = true;
    } else if (autoResult === 'UNKNOWN') {
        document.getElementById('editAutoResultUnknown').checked = true;
    }
    
    document.getElementById('editDialog').classList.remove('hidden');
}

function closeEditDialog() {
    document.getElementById('editDialog').classList.add('hidden');
    editUuid = null;
}

async function submitEditTestcase(e) {
    e.preventDefault();
    
    if (!editUuid) return;
    
    const tc = testcases.find(t => t.uuid === editUuid);
    if (!tc) return;
    
    const caseName = document.getElementById('editCaseName').value.trim();
    const testSteps = document.getElementById('editTestSteps').value.trim();
    const analysis = document.getElementById('editAnalysis').value.trim();
    const manualResultRadio = document.querySelector('input[name="editManualResult"]:checked');
    const manualResult = manualResultRadio ? manualResultRadio.value : '';
    const autoResultRadio = document.querySelector('input[name="editAutoResult"]:checked');
    const autoResult = autoResultRadio ? autoResultRadio.value : '';
    
    tc.case_name = caseName;
    tc.test_steps = testSteps;
    tc.manual_result = manualResult;
    tc.auto_result = autoResult;
    tc.analysis = analysis;
    categories[currentCategory] = testcases;
    
    await Api.saveCategoryTestcases(currentCategory, testcases);
    renderTestcaseTable();
    updateStats();
    closeEditDialog();
    showToast('编辑成功', 'success');
}

async function deleteTestcase(index) {
    if (!await showConfirm('确定删除该用例？')) return;
    
    testcases.splice(index, 1);
    categories[currentCategory] = testcases;
    
    await Api.saveCategoryTestcases(currentCategory, testcases);
    
    // 重新计算页数，如果当前页没有数据则跳到上一页
    const totalPages = Math.ceil(testcases.length / pageSize) || 1;
    if (currentPage > totalPages) {
        currentPage = totalPages;
    }
    
    renderTestcaseTable();
    updateStats();
    updateToolbar();
    showToast('删除成功', 'success');
}

async function deleteSelected() {
    if (selectedUuids.size === 0) return;
    if (!await showConfirm(`确定删除 ${selectedUuids.size} 个用例？`)) return;
    
    testcases = testcases.filter(tc => !selectedUuids.has(tc.uuid));
    categories[currentCategory] = testcases;
    selectedUuids.clear();
    
    await Api.saveCategoryTestcases(currentCategory, testcases);
    renderTestcaseTable();
    renderCategoryList();
    updateStats();
    updateToolbar();
    updateTableToolbar();
    showToast('删除成功', 'success');
}

function updateSelectedResult() {
    if (selectedUuids.size === 0) return;
    document.getElementById('resultDialog').classList.remove('hidden');
}

function closeResultDialog() {
    document.getElementById('resultDialog').classList.add('hidden');
}

async function submitUpdateResult() {
    const result = document.querySelector('input[name="manualResult"]:checked').value;
    
    testcases.forEach(tc => {
        if (selectedUuids.has(tc.uuid)) {
            tc.manual_result = result;
        }
    });
    categories[currentCategory] = testcases;
    selectedUuids.clear();
    
    await Api.saveCategoryTestcases(currentCategory, testcases);
    renderTestcaseTable();
    updateStats();
    updateTableToolbar();
    closeResultDialog();
    showToast('结果已更新', 'success');
}

function openReport(relativePath) {
    // 调用后端打开路径
    Api.openPath(relativePath);
}

async function executeSelectedCases() {
    if (!config.work_dir) {
        showToast('请先设置AutoTest目录', 'warning');
        return;
    }
    if (!config.testset_root) {
        showToast('请先设置测试集目录', 'warning');
        return;
    }
    if (selectedUuids.size === 0) {
        showToast('请先勾选用例', 'warning');
        return;
    }
    
    const casesToExecute = [];
    testcases.forEach(tc => {
        if (selectedUuids.has(tc.uuid)) {
            casesToExecute.push({ category: currentCategory, testcase: tc });
        }
    });
    
    await doExecute(casesToExecute);
}

async function executeCategory() {
    if (!config.work_dir) {
        showToast('请先设置AutoTest目录', 'warning');
        return;
    }
    if (!config.testset_root) {
        showToast('请先设置测试集目录', 'warning');
        return;
    }
    if (!currentCategory) {
        showToast('请先选择分类', 'warning');
        return;
    }
    
    const casesToExecute = testcases.map(tc => ({ category: currentCategory, testcase: tc }));
    await doExecute(casesToExecute);
}

async function doExecute(casesToExecute) {
    // 1. 先检查临时文件
    try {
        const checkResult = await Api.checkTempFiles();
        
        if (checkResult.has_temp_files) {
            if (!await showConfirm(`发现 ${checkResult.count} 个临时文件残留，可能有任务正在执行。\n是否清理并继续执行？`)) {
                showToast('已取消执行', 'warning');
                return;
            }
            // 3. 用户确认，清理临时文件
            const clearResult = await Api.clearTempFiles();
            if (clearResult.success) {
                showToast(`已清理 ${clearResult.cleared} 个残留文件`, 'success');
            }
        }
    } catch (e) {
        console.error('检查临时文件失败:', e);
    }
    
    // 4. 执行任务
    showToast('正在启动执行，请查看命令行窗口...', 'info');
    
    const result = await Api.executeTest(casesToExecute);
    
    if (result.success) {
        showToast('执行已启动，完成后请刷新页面查看结果', 'success');
    } else {
        showToast(result.error || '执行失败', 'error');
    }
    
    selectedUuids.clear();
    updateToolbar();
    updateTableToolbar();
}

function showToast(message, type) {
    const toast = document.getElementById('toast');
    toast.textContent = message;
    toast.className = 'toast ' + type;
    toast.classList.remove('hidden');
    
    setTimeout(() => {
        toast.classList.add('hidden');
    }, 2000);
}

let confirmResolve = null;

function showConfirm(message) {
    return new Promise(resolve => {
        confirmResolve = resolve;
        document.getElementById('confirmMessage').textContent = message;
        document.getElementById('confirmDialog').classList.remove('hidden');
    });
}

function confirmOk() {
    document.getElementById('confirmDialog').classList.add('hidden');
    if (confirmResolve) {
        confirmResolve(true);
        confirmResolve = null;
    }
}

function confirmCancel() {
    document.getElementById('confirmDialog').classList.add('hidden');
    if (confirmResolve) {
        confirmResolve(false);
        confirmResolve = null;
    }
}

async function exportSelectedReports() {
    if (!currentCategory) {
        showToast('请先选择分类', 'warning');
        return;
    }
    
    const uuids = Array.from(selectedUuids);
    const exportAll = uuids.length === 0;
    
    if (!exportAll) {
        if (!await showConfirm(`打包选中的 ${uuids.length} 个用例报告？`)) return;
    } else {
        if (!await showConfirm(`打包当前分类所有报告？`)) return;
    }
    
    showToast('正在打包...', 'info');
    
    const result = await Api.exportReports(currentCategory, exportAll ? [] : uuids);
    
    if (result.success && result.blob) {
        const timestamp = new Date().toISOString().replace(/[-:T]/g, '').split('.')[0];
        const filename = `${currentCategory}_reports_${timestamp}.zip`;
        const url = URL.createObjectURL(result.blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = filename;
        link.click();
        URL.revokeObjectURL(url);
        showToast('打包完成', 'success');
    } else {
        showToast(result.error || '打包失败', 'error');
    }
}

function importReports() {
    document.getElementById('importFileInput').click();
}

async function handleImportFile(event) {
    const file = event.target.files[0];
    if (!file) return;
    
    if (!await showConfirm(`导入报告文件 ${file.name}？`)) {
        event.target.value = '';
        return;
    }
    
    showToast('正在导入...', 'info');
    
    const result = await Api.importReports(file);
    
    if (result.success) {
        showToast(`导入成功，共 ${result.imported_count} 个文件`, 'success');
        // 重新加载当前分类
        if (currentCategory) {
            await selectCategory(currentCategory);
        }
    } else {
        showToast(result.error || '导入失败', 'error');
    }
    
    event.target.value = '';
}

function importBatchJson() {
    document.getElementById('importBatchJsonInput').click();
}

async function handleImportBatchJson(event) {
    const file = event.target.files[0];
    if (!file) return;
    
    const fileName = file.name.replace('.json', '');
    
    if (!await showConfirm(`导入 JSON 文件 ${file.name} 到分类「${fileName}」？\n非标字段将被丢弃。`)) {
        event.target.value = '';
        return;
    }
    
    showToast('正在导入...', 'info');
    
    const result = await Api.importBatchJson(file, fileName);
    
    if (result.success) {
        let msg = `导入成功，共 ${result.imported_count} 条用例`;
        if (result.is_new_category) {
            msg += `（新建分类「${result.category}」）`;
        } else {
            msg += `（追加到分类「${result.category}」）`;
        }
        showToast(msg, 'success');
        await loadCategories();
        if (result.category) {
            await selectCategory(result.category);
        }
    } else {
        showToast(result.error || '导入失败', 'error');
    }
    
    event.target.value = '';
}

document.addEventListener('DOMContentLoaded', init);