const { URL } = require('url');

function parseQueryParams(urlString) {
    try {
        const url = new URL(urlString);
        const params = {};
        for (const [key, value] of url.searchParams.entries()) {
            params[key] = value;
        }
        return params;
    } catch (error) {
        console.error('错误：无法解析 URL，请检查格式是否正确。');
        console.error(error.message);
        process.exit(1);
    }
}

function buildUnifiedParams(params) {
    const required = ['aid', 'event_type', 'start_time', 'end_time', 'issue_id'];
    for (const key of required) {
        if (!params[key]) {
            console.error(`错误：URL 缺少必要参数 "${key}"。`);
            process.exit(1);
        }
    }

    const appId = parseInt(params.aid, 10);
    const startTime = parseInt(params.start_time, 10) * 1000;
    const endTime = parseInt(params.end_time, 10) * 1000;

    if (isNaN(appId) || isNaN(startTime) || isNaN(endTime)) {
        console.error('错误：aid、start_time、end_time 必须为有效数字。');
        process.exit(1);
    }

    return {
        filter: {
            app_id: appId,
            end_time: endTime,
            event_type: params.event_type,
            start_time: startTime
        },
        issue_id: params.issue_id
    };
}

const urlArg = process.argv[2];
if (!urlArg) {
    console.error('用法：node url-query-parser.js "完整的URL"');
    process.exit(1);
}

const rawParams = parseQueryParams(urlArg);
const result = buildUnifiedParams(rawParams);
console.log(JSON.stringify(result, null, 2));
