import pandas as pd
import json
import os


def collect_test_case(excel_file_path, output_file_path="test_cases.json"):
    """
    从Excel文件中收集测试用例并转换为JSON格式
    
    Args:
        excel_file_path (str): Excel文件路径
        output_file_path (str): 输出JSON文件路径，默认为test_cases.json
    
    Returns:
        str: 输出JSON文件路径
    """
    
    # 检查Excel文件是否存在
    if not os.path.exists(excel_file_path):
        raise FileNotFoundError(f"Excel文件不存在: {excel_file_path}")
    
    try:
        # 读取Excel文件
        df = pd.read_excel(excel_file_path)
        
        # 检查必要的列是否存在
        required_columns = ['用例_名称', '用例_APKRelativity', '应用名', '应用版本号', '用例_测试步骤']
        missing_columns = [col for col in required_columns if col not in df.columns]
        
        if missing_columns:
            raise ValueError(f"Excel文件中缺少必要的列: {missing_columns}")
        
        # 转换数据
        test_cases = []
        for index, row in df.iterrows():
            case = {
                "case_name": row['用例_名称'],
                "bundle_name": row['用例_APKRelativity'],
                "app_name": row['应用名'],
                "test_steps": f"启动{row['应用名']}应用，{row['用例_测试步骤']}"
            }
            test_cases.append(case)
        
        # 保存为JSON文件
        with open(output_file_path, 'w', encoding='utf-8') as f:
            json.dump(test_cases, f, ensure_ascii=False, indent=2)
        
        print(f"成功处理 {len(test_cases)} 个测试用例，已保存到: {output_file_path}")
        return output_file_path
        
    except Exception as e:
        raise Exception(f"处理Excel文件时出错: {str(e)}")


if __name__ == "__main__":
    # 示例用法
    excel_path = "../../tests/TOP225核心功能用例-史浩浩.xlsx"
    json_path = "../../tests/test_cases.json"
    
    try:
        result_path = collect_test_case(excel_path, json_path)
        print(f"执行成功！输出文件: {result_path}")
    except Exception as e:
        print(f"执行失败: {str(e)}")