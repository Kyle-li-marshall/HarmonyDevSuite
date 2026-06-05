/**
 * API 封装模块
 * 所有后端 API 调用都通过此模块处理
 */

const API_BASE = '';

async function apiGet(path) {
    const response = await fetch(API_BASE + path);
    return response.json();
}

async function apiPost(path, data) {
    const response = await fetch(API_BASE + path, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data)
    });
    return response.json();
}

async function apiDelete(path) {
    const response = await fetch(API_BASE + path, { method: 'DELETE' });
    return response.json();
}

async function apiPut(path, data) {
    const response = await fetch(API_BASE + path, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data)
    });
    return response.json();
}

const Api = {
    getConfig: () => apiGet('/api/config'),
    
    getCategories: () => apiGet('/api/categories'),
    
    saveCategories: (categories) => apiPost('/api/categories', categories),
    
    saveCategoryTestcases: (name, testcases) => apiPost('/api/category/' + encodeURIComponent(name) + '/testcases', testcases),
    
    createCategory: (name) => apiPost('/api/category', { name }),
    
    deleteCategory: (name) => apiDelete('/api/category/' + encodeURIComponent(name)),
    
    renameCategory: (name, newName) => apiPut('/api/category/' + encodeURIComponent(name), { new_name: newName }),
    
    getReports: (category) => apiGet('/api/reports/' + encodeURIComponent(category)),
    
    saveReports: (category, reports) => apiPost('/api/reports/' + encodeURIComponent(category), reports),
    
    executeTest: (cases) => apiPost('/api/execute', { cases }),
    
    openPath: (path) => apiPost('/api/open-path', { path }),
    
    checkTempFiles: () => apiGet('/api/check-temp-files'),
    
    clearTempFiles: () => apiPost('/api/clear-temp-files', {}),
    
    exportReports: async (category, uuids) => {
        const response = await fetch('/api/reports/export', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ category, uuids })
        });
        
        if (response.headers.get('content-type')?.includes('application/json')) {
            return response.json();
        }
        
        return { success: true, blob: await response.blob() };
    },
    
    importReports: async (file) => {
        const formData = new FormData();
        formData.append('file', file);
        const response = await fetch('/api/reports/import', {
            method: 'POST',
            body: formData
        });
        return response.json();
    },
    
    checkFormat: () => apiGet('/api/check-format'),
    
    convertFormat: (categories) => apiPost('/api/convert-format', { categories }),
    
    importBatchJson: async (file, category) => {
        const formData = new FormData();
        formData.append('file', file);
        formData.append('category', category);
        const response = await fetch('/api/import-batch-json', {
            method: 'POST',
            body: formData
        });
        return response.json();
    }
};