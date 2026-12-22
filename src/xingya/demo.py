"""Deterministic authored examples; this module never calls a language model."""
from .models import BookSettings

THEMES = {
    "森林冒险": {
        "asset": "forest", "title": "与会发光的森林", "subtitle": "沿着萤火虫的光，找到一起前行的勇气",
        "scenes": [
            ("树洞里的邀请", "清晨，{name}带着最喜欢的{interest}笔记本走进森林。一片金色树叶飘进手心，上面写着：今天的森林音乐会，需要一位小帮手。{name}轻轻敲了敲树洞的门，一只戴着围巾的小松鼠探出脑袋。", "A child finding a golden leaf beside a hollow oak tree with a friendly squirrel"),
            ("小溪上的难题", "小松鼠领着{name}来到小溪边，发现通向音乐会的小木桥被雨水冲歪了。{name}本想一步跳过去，可小松鼠摇摇头：我们可以慢慢想办法。{name}发现岸边有结实的树枝，便和伙伴一起把树枝排好、扎牢。", "The child and squirrel safely building a little bridge over a shallow stream"),
            ("听见小小的声音", "桥下传来细细的哭声，原来是一只小刺猬找不到回家的路。{name}蹲下来问它记得什么。小刺猬说：家门口有三朵蓝花。{name}把{interest}时学会的仔细观察用在这里，终于在蕨叶后发现了一条开着蓝花的小路。", "The child comforting a small hedgehog near blue flowers and ferns"),
            ("风里的约定", "穿过花丛，一阵风吹散了音乐会的邀请卡。{name}没有着急责怪谁，而是招呼伙伴：我们一起捡起来吧。松鼠爬高，刺猬守住路口，{name}接住最后一张卡片。三个伙伴相视一笑，约定以后遇到难题先听听彼此的想法。", "Three friends gathering colorful invitation cards in a gentle forest breeze"),
            ("星光下的音乐会", "傍晚，萤火虫点亮了树梢，森林音乐会开始了。{name}把树叶当作小鼓，小松鼠敲松果，小刺猬轻轻摇动铃铛。声音起初有些乱，大家放慢节奏，听着彼此的声音，终于奏出一段温柔又快乐的旋律。", "A warm woodland concert at twilight with glowing fireflies and friendly animals"),
            ("把光带回家", "回家的路上，小松鼠送给{name}一颗闪亮的松果。{name}把今天的经历画进{interest}笔记本，并写下：{moral}。那不是一句遥远的大道理，而是今天一起搭桥、找路和演奏时，心里亮起来的小小的光。", "The child returning home with a glowing pinecone beneath the stars")],
    },
    "星际旅行": {
        "asset": "space", "title": "的星星邮递员", "subtitle": "一封跨过银河的信，带来宇宙里温暖的相遇",
        "scenes": [
            ("窗边的星船", "{name}正在整理{interest}的小收藏，窗外忽然停下一艘像月牙一样的星船。船长是一只圆滚滚的机器人，它举着一封银色的信：我们要把这封信送到微光星球，你愿意帮忙吗？{name}点点头，系好安全带，开始了想象中的星际旅行。", "A child greeting a round friendly robot aboard a crescent shaped spaceship"),
            ("绕过星尘", "星船驶进一片闪闪的星尘，导航屏幕变得模糊了。机器人急得转圈，{name}说：我们先停下来，一起看看地图。他们找到一颗明亮的路标星，把船速调慢，沿着安全航线绕过星尘，重新看见了前方的银河。", "A crescent spaceship carefully passing colorful stardust and a bright guiding star"),
            ("月亮集市", "他们在月亮集市补充能量，遇见一位找不到摊位的小外星人。{name}拿出{interest}的小卡片，请它画出记得的招牌。凭着一张弯弯曲曲的图，他们找到了卖星星面包的铺子。小外星人开心地送给他们一份热乎乎的点心。", "A peaceful moon market with star shaped bread and gentle little aliens"),
            ("修好一束光", "到了微光星球，灯塔却没有亮。机器人发现一根连接线松了，{name}帮忙照着说明书，一步步核对开关。机器人接好线，{name}轻轻按下按钮，一束柔和的光穿过云层，照亮了回家的路。", "The child helping a robot restore a small lighthouse on a pastel planet"),
            ("终于送达的信", "灯塔旁住着一位星星奶奶。{name}把信递给她，信里是一幅来自远方的画：许多孩子手牵着手，画着他们看见的同一片夜空。星星奶奶笑得眼睛弯弯：原来这么远的地方，也有人记得我。大家围坐下来，分享各自的小故事。", "A gentle star grandmother reading a letter with the child and round robot"),
            ("同一片星空", "星船把{name}送回窗前。{name}给{interest}的收藏添了一张星空画，并写下今天的发现：{moral}。仰头看去，那些星星依然很远，但每一束光都像一个新朋友，在安静地说晚安。", "The child waving goodbye to a tiny spaceship from a cozy bedroom window")],
    },
    "海洋探索": {
        "asset": "ocean", "title": "与珊瑚城的秘密", "subtitle": "潜入蓝色梦境，听见大海和伙伴们的心声",
        "scenes": [
            ("蓝色的邀请", "{name}带着{interest}的小本子来到海洋馆，一扇想象之门悄悄打开。门后是一艘透明的小潜艇，海龟向导微笑着招手：今天，珊瑚城需要一位细心的观察员。{name}坐进安全的船舱，透过圆圆的窗户向海底出发。", "A child in a clear little submarine meeting a friendly sea turtle"),
            ("迷路的小海马", "一只小海马在水草间绕来绕去，找不到伙伴。{name}没有催它快点，而是听它描述记得的地方：一块像爱心的石头。{name}仔细看着窗外，终于在沙地边认出了那块石头，小海马沿着水草回到了熟悉的家。", "The child and sea turtle helping a tiny seahorse find a heart shaped rock"),
            ("珊瑚的颜色", "珊瑚城像一座彩色花园。{name}用观察{interest}时的耐心，发现有一小片珊瑚旁缠着旧绳子。海龟说，清理要交给专业的海洋救助员。{name}记下位置，发出求助信号，和伙伴一起等待安全的帮助。", "A beautiful coral garden with a turtle guide and a safe observation submarine"),
            ("海底清理日", "救助员来到珊瑚旁，轻轻取下旧绳子。{name}在船舱里帮忙记录，章鱼用小旗子提醒鱼群绕行。每个人都做自己能做的事，珊瑚旁很快恢复了整洁。海龟说：照顾大海，可以从把自己的垃圾带走开始。", "Ocean rescuers carefully cleaning a coral reef while marine friends watch safely"),
            ("鲸鱼的歌", "远处传来低低的歌声，一头鲸鱼带着孩子游过深蓝色的海水。{name}把潜艇停在远处，安静地听，没有追赶也没有打扰。那歌声像很慢很慢的摇篮曲，让{name}明白，喜欢一个朋友，也要尊重它自己的空间。", "A mother whale and calf singing in the blue distance beyond the submarine"),
            ("送给大海的礼物", "回到岸边，{name}画下珊瑚城的模样，把{interest}的小本子翻到新的一页，写下：{moral}。第二天，{name}带上可重复使用的水杯，把野餐后的垃圾分类收好。送给大海的礼物，就藏在这些认真完成的小事里。", "The child on a clean sunny beach holding a notebook and reusable water bottle")],
    },
}


# Authored short-sentence variants for ages 3–5. This is a basic template
# adaptation, not a claim of validated developmental or literacy assessment.
YOUNG_SCENES = {
    "森林冒险": [
        "{name}喜欢{interest}。今天，一片金叶子飘来了。小松鼠说：森林要开音乐会啦。{name}开心地跟着朋友出发。",
        "小溪挡住了路。{name}停在岸边，没有跳过去。小松鼠请来大熊，修好了桥。大家慢慢走过桥，还向大熊说了谢谢。",
        "小刺猬迷路了。{name}轻声问：你的家在哪里？小刺猬说：在蓝花旁边。大家一起找到蓝花，也找到了它的家。",
        "风把卡片吹散了。{name}捡起一张，小松鼠也捡起一张。大家一起帮忙，很快就找齐了卡片。朋友们笑了。",
        "天快黑了，萤火虫亮起来。{name}和小松鼠一起唱歌。你听我，我听你。森林里响起快乐的歌声。",
        "{name}回家了，把今天的事画进{interest}小本子。{name}记住了：{moral}。帮助朋友，心里也暖暖的。",
    ],
    "星际旅行": [
        "{name}喜欢{interest}。窗外来了一艘星星船。圆圆的机器人说：我们去送一封信吧。{name}坐进船里，系好了安全带。",
        "前面有一团星尘。{name}说：先停一停吧。大家一起看地图，找到安全的路。小船慢慢向前开。",
        "月亮上有个小集市。一个小外星人找不到家了。{name}听它讲，还请它画了图。大家照着图，找到了熟悉的小店。",
        "灯塔不亮了。{name}在安全的地方等着。机器人修好了灯。柔柔的光亮起来，照出了回家的路。",
        "星星奶奶收到信了。信里有一幅画，是远方的朋友送来的。奶奶笑了。{name}也和她坐在一起，说了好多开心的事。",
        "小船送{name}回家了。{name}在{interest}的小本子上画了星星，还写下：{moral}。窗外的星星，好像也在说晚安。",
    ],
    "海洋探索": [
        "{name}喜欢{interest}。在想象的海底，{name}坐进小潜艇。海龟说：我们去看大海吧。窗外有小鱼，还有摇摇的水草。",
        "小海马找不到家了。{name}问：你的家是什么样？小海马说：旁边有爱心石头。大家找到石头，小海马开心地回家了。",
        "珊瑚旁有一条旧绳子。{name}没有碰它。海龟请来了救助员。大家在远处等着，让专业的人来帮忙。",
        "救助员取走了旧绳子。小鱼又能自在地游了。{name}说：我们也要把垃圾带走。海龟笑着点点头。",
        "鲸鱼妈妈和宝宝游来了。它们唱着慢慢的歌。{name}在远处听，没有追过去。安静地陪着朋友，也很好。",
        "{name}回到岸边，在{interest}小本子上画了大海。今天记住了：{moral}。{name}收好垃圾，还向大海说了再见。",
    ],
}


def demo_story(settings: BookSettings):
    theme = THEMES[settings.theme]
    values = settings.model_dump()
    scenes = theme["scenes"]
    if settings.age <= 5:
        scenes = [(title, YOUNG_SCENES[settings.theme][index], visual)
                  for index, (title, _, visual) in enumerate(scenes)]
    if settings.page_count == 4:
        scenes = [scenes[index] for index in (0, 1, 4, 5)]
    pages = []
    for index, (title, narrative, visual) in enumerate(scenes, 1):
        if settings.page_count == 4 and settings.theme == "森林冒险" and settings.age >= 6 and index == 3:
            # The six-page edition introduces the hedgehog on its third page;
            # that scene is omitted in the four-page edition.
            narrative = narrative.replace("森林音乐会开始了。", "森林音乐会开始了，新朋友小刺猬也带着铃铛来了。")
        pages.append({"id": index, "title": title, "text": narrative.format(**values),
                      "image_url": f"/static/assets/{theme['asset']}.png", "audio_url": None,
                      "visual_prompt": f"{settings.style}儿童绘本。主角{name_description(settings)}。{visual}. No text, no watermark. 演示参考插画，未按此提示实时生成。"})
    return {"title": settings.name + theme["title"], "subtitle": theme["subtitle"],
            "characters": [{"name": settings.name, "appearance": name_description(settings)},
                           {"name": "向导伙伴", "appearance": {"forest": "戴橘色围巾的小松鼠", "space": "圆圆的白色友善机器人", "ocean": "背着绿色龟壳的友善海龟"}[theme["asset"]]}],
            "pages": pages}


def name_description(settings):
    return f"{settings.name}是一只奶油白色长耳小兔，戴青绿色围巾、背赭黄色小背包，好奇而友善；故事面向{settings.age}岁儿童，主角爱好是{settings.interest}"
