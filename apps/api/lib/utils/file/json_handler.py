from __future__ import annotations

import json
import os
from typing import Any

from lib.log import logger as log


def write_json_file(
    filepath: str | None = None,
    *,
    filename: str,
    data: Any = None,
    encoding: str = "utf-8",
    mode: str = "w",
    **kwargs,
) -> None:
    """
    写入 json 文件

    :param filepath: 文件路径
    :param filename: 文件名
    :param data: 要写入的数据
    :param encoding: 编码格式
    :param mode: 文件打开模式
    :param kwargs: 传递给 json.dump 的其他参数
    :return:
    """
    if filepath is not None:
        if not os.path.exists(filepath):
            os.makedirs(filepath)
        _file = os.path.join(filepath, filename)
    else:
        _file = filename
    if not _file:
        log.warning("写入 json 文件失败，文件名为空")
        raise ValueError("写入 json 文件失败，文件名为空")
    try:
        # 设置默认的格式化参数，如果用户没有指定的话
        default_kwargs = {"ensure_ascii": False, "indent": 4}
        default_kwargs.update(kwargs)

        with open(_file, encoding=encoding, mode=mode) as f:
            json.dump(data, f, **default_kwargs)
    except Exception as e:
        log.error(f'写入文件 "{filename}" 错误: {e}')
        raise e
    else:
        log.info(f"写入文件 {filename} 成功")
