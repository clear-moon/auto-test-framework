from typing import Any

from faker import Faker

from lib.utils.custom_providers import CustomDateProvider, CustomStringProvider


class CustomFaker(Faker):
    """继承Faker类并添加自定义方法。"""

    def __init__(self, language="zh_CN"):
        super().__init__(language)
        # 添加两个提供者，注意顺序，后者会覆盖前者的同名方法
        self.add_provider(CustomStringProvider)
        self.add_provider(CustomDateProvider)

    def custom_string(self, max_length: int) -> str:
        """
        生成一个不超过指定长度的随机字符串。

        :param max_length: 字符串的最大长度。
        :return: 符合长度要求的随机字符串。
        """
        random_string = self.word()
        return (
            random_string[:max_length]
            if len(random_string) > max_length
            else random_string
        )

    def custom_name(self, max_length: int) -> str:
        """
        生成一个不超过指定长度的随机姓名。
        :param max_length: 姓名的最大长度。
        :return: 符合长度要求的随机姓名。
        """
        random_name = self.name()
        return (
            random_name[:max_length] if len(random_name) > max_length else random_name
        )


def get_custom_faker(language: str = "zh_CN") -> CustomFaker:
    """
    返回自定义faker 实例

    参数:
    - language: 语言设置，默认为 'zh_CN'

    返回:
    - 自定义faker 实例
    """
    # 创建 Faker 实例
    fake = CustomFaker(language)

    return fake


def generate_custom_unique_data(
    custom_data: Any, repeat_exist: Any, count: int = 10
) -> Any:
    """
    根据自定义的条件，生成随机数据

    参数:
    - custom_data: 自定义的生成的数据，如：faker.phone_number()
    - repeat_exist: 重复存在的检查函数
    - count: 验证是否重复的次数，默认为10

    返回:
    - 返回生成的随机数据
    """
    num = 0
    random_unique_data = None
    while num < count:
        # 获取随机数据
        random_unique_data = custom_data
        # 判断是否重复
        if not repeat_exist(random_unique_data):
            break
        num += 1
    assert num < count, f"超过限制次数: {count}次，退出循环并抛出错误"
    return random_unique_data


# 预实例化默认的英文faker实例，便于直接使用
fake = get_custom_faker("en_US")
fake_en = fake  # 明确的英文别名
fake_cn = get_custom_faker("zh_CN")
