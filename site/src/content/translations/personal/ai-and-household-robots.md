---
title: "从倒咖啡到写代码，人工智能为何走出了两条路"
description: "从早期工业机械臂、深蓝和万维网，到能折毛巾的实验机器人，看看数据、反馈和部署条件怎样改变了自动化的顺序。"
socialTitle: "从咖啡到代码"
socialDescription: "人工智能为何先在屏幕里普及，通用家务机器人又难在哪里。"
lang: zh-CN
draft: false
---

1967 年，在洛杉矶比尔特莫尔酒店的一场演示上，贝蒂·迈拉端着杯碟，让一台名叫 Unimate 的机器给她倒咖啡。照片里，她只需把杯子托在壶嘴下方，机械臂就能完成剩下的动作。六年前，通用汽车已经把这个系列的首台工业机器人装上生产线，让它从压铸机里取出零件。同一种机器能进工厂，也能给观众表演倒咖啡。可若让它进一间陌生的厨房，先找到杯子，倒完后再收拾台面，工程师面对的就是另一个问题。 [演示照片及原始档案说明](https://commons.wikimedia.org/wiki/File:Unimate_pouring_coffee_for_a_woman_at_Biltmore_Hotel,_1967.jpg) · [亨利·福特博物馆藏品档案](https://www.thehenryford.org/collections/explore/artifact/183434)

几十年后，能生成程序的模型已经通过网络走到用户面前。让一台机器在不同人家的厨房里独立干活，要求它看懂每个现场，还要把动作做对。早期工业机器人其实走在前面。后来两条路拉开距离，和任务怎样被记录、检验和交付有关。

<figure>
  <a href="/images/personal/ai-and-household-robots/unimate-coffee.webp"><img src="/images/personal/ai-and-household-robots/unimate-coffee.webp" width="1280" height="1179" loading="lazy" decoding="async" alt="黑白照片中，贝蒂·迈拉把杯子托在机械臂所持咖啡壶的壶嘴下。" /></a>
  <figcaption>1967 年，Unimate 在洛杉矶比尔特莫尔酒店演示倒咖啡，贝蒂·迈拉亲手把杯子对准壶嘴。<a href="https://commons.wikimedia.org/wiki/File:Unimate_pouring_coffee_for_a_woman_at_Biltmore_Hotel,_1967.jpg">Frank Q. Brown 摄，《洛杉矶时报》</a>，<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>，缩放并转为 WebP，分享图取局部。</figcaption>
</figure>

## 工厂先把环境固定下来

压铸工位的机械臂有明确的起点和终点。零件从固定位置出现，机器在规定时机取件，工装把工件摆成便于抓取的姿态。出问题时，工人可以停机查找偏差。把周围的条件安排好，原本危险或重复的体力活就能拆成一组可反复执行的动作。工厂因此成了机械臂最早派上用场的地方之一。

<figure>
  <img src="/images/personal/ai-and-household-robots/factory-welding-robot-workcell.webp" width="1400" height="1050" alt="高度结构化汽车产线上的六轴工业焊接机械臂阵列，每个工件均由夹具精确固定位置与姿态。" loading="lazy" decoding="async" />
  <figcaption>高度结构化汽车生产线上的六轴工业机械臂阵列：夹具与工装预先锁定了每个零件的位置与姿态，使工业自动化能把复杂任务拆解为精确可重复的轨迹。摄影：Phasmatisnox，来源 Wikimedia Commons，CC BY 3.0。</figcaption>
</figure>

研究人员也很早就试着让机器人自己决定怎么动。1966 年至 1972 年，斯坦福研究所开发了轮式机器人 Shakey。研究人员可以给它一个目标，例如把木块推离平台。计算机根据摄像头和传感器提供的信息制定行动计划，再指挥它移动。实验场地有相通的房间、斜坡和可识别的木块，研究团队能控制场地的变化。即便在这里，走到目标面前和认出那个目标，也是系统要分别解决的问题。 [斯坦福研究所技术报告](https://www.sri.com/publication/artificial-intelligence-pubs/shakey-the-robot-pub/) · [计算机历史博物馆的 Shakey 展览档案](https://www.computerhistory.org/revolution/artificial-intelligence-robotics/13/289)

<figure style="max-width: 430px; margin-inline: auto;">
  <a href="/images/personal/ai-and-household-robots/shakey.webp"><img src="/images/personal/ai-and-household-robots/shakey.webp" width="733" height="1100" loading="lazy" decoding="async" alt="博物馆展柜中的 Shakey 轮式机器人，机身上方装有摄像设备。" /></a>
  <figcaption>计算机历史博物馆展出的 Shakey，机身上方装有摄像设备，底部用轮子移动。<a href="https://commons.wikimedia.org/wiki/File:SRI_Shakey_robot,_1969,_Computer_History_Museum.jpg">The wub 摄</a>，<a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>，缩放并转为 WebP。</figcaption>
</figure>

## 棋盘已经替计算机描述了世界

1988 年，机器人研究者汉斯·莫拉维克在《心智之子》中指出，让计算机在智力测验或棋类游戏中表现出色，比赋予它幼儿的感知和行动能力容易得多。后来人们把这项观察称为莫拉维克悖论。对人而言，成年后学会的棋艺显然比伸手拿杯子难。人拿杯子时，会用眼睛估位置、用手感觉杯子有没有滑动，并随时调整力道。这些步骤平常很少进入意识，做机器时却得逐项解决。 [莫拉维克《心智之子》](https://publications.ri.cmu.edu/mind-children-the-future-of-robot-and-human-intelligence) · [触觉与滑动检测研究综述](https://ieeexplore.ieee.org/abstract/document/8453829/authors)

1997 年，IBM 的深蓝在国际象棋比赛中击败了在位世界冠军加里·卡斯帕罗夫。它拿到的是用数据表示的棋局，棋子的种类、位置和合法走法都很明确。研究人员可以把精力用在搜索接下来的局面。若把同一盘棋摆到一台机械臂面前，要让它亲手走棋，还得处理棋子的遮挡、抓取位置和落子精度。走棋规则清楚，只解决了其中一部分。 [IBM 深蓝历史档案](https://www.ibm.com/history/deep-blue)

<figure style="max-width: 430px; margin-inline: auto;">
  <a href="/images/personal/ai-and-household-robots/deep-blue.webp"><img src="/images/personal/ai-and-household-robots/deep-blue.webp" width="734" height="1100" loading="lazy" decoding="async" alt="计算机历史博物馆展厅里的黑色 IBM 深蓝机柜。" /></a>
  <figcaption>计算机历史博物馆展出的 IBM 深蓝。棋局以数据送入电脑，搜索棋步可以专注于棋盘上的变化。<a href="https://commons.wikimedia.org/wiki/File:IBM_Deep_Blue_at_Computer_History_Museum_(9361685537).jpg">Anton Chiang 摄</a>，<a href="https://creativecommons.org/licenses/by/2.0/">CC BY 2.0</a>，缩放并转为 WebP。</figcaption>
</figure>

## 万维网积累了可以学的材料

1990 年底，蒂姆·伯纳斯·李在欧洲核子研究中心用一台 NeXT 电脑运行了首个万维网服务器和浏览器。随着网页传播开来，程序、技术文档和论坛讨论也逐渐可以从网络获得。程序员原本为了分享代码、解释一个报错或记录一项改动，把输入、解决办法和运行结果写了下来。多年后，这些记录可以用来训练模型。2021 年，Codex 的研究论文就记载了怎样用公开的 GitHub 代码训练一个已有的语言模型，再通过单元测试评估它生成的 Python 函数。 [欧洲核子研究中心的万维网简史](https://home.cern/science/computing/the-birth-of-the-web/short-history-web/) · [Codex 研究论文](https://arxiv.org/abs/2107.03374)

<figure>
  <a href="/images/personal/ai-and-household-robots/first-web-server.webp"><img src="/images/personal/ai-and-household-robots/first-web-server.webp" width="1280" height="960" loading="lazy" decoding="async" alt="欧洲核子研究中心展出的 NeXT 电脑和显示器，机箱上贴着提醒勿断电的纸条。" /></a>
  <figcaption>伯纳斯·李用作首个万维网服务器的 NeXT 电脑，机箱上的纸条提醒旁人别关机。<a href="https://commons.wikimedia.org/wiki/File:First_Web_Server.jpg">Coolcaesar 摄</a>，<a href="https://creativecommons.org/licenses/by-sa/3.0/">CC BY-SA 3.0</a>，缩放并转为 WebP。</figcaption>
</figure>

叠衣服的视频同样能从网上找到。视频能让机器看到一条毛巾怎样展开，却往往只有拍摄角度所见的画面。训练机械臂还需要知道，这幅画面出现时，夹爪往哪里动、夹住了哪一层布，动作做完以后布又落到了哪里。人的手指和机器的夹爪形状不同，同一条毛巾还有干湿、厚薄和折痕的变化。一类有用的训练记录就得把画面和机器人自己的动作对齐，通常需要用实体设备采集，或借助仿真生成。伯克利的肯·戈德堡在 2025 年讨论过这个数据缺口。它关乎每条记录包含什么，也关乎收集这些记录要花多少工夫。 [戈德堡发表于《科学·机器人学》的评论](https://autolab.berkeley.edu/assets/publications/media/GOFE-Can-Close-the-100000-Year-Robot-Data-Gap-Science-Robotics-Aug-2025-scirobotics.aea7390.pdf)

## 试错要把现场恢复原样

程序生成后，可以让编译器检查语法，再用一组已知输入验证输出。失败时，系统可以保存报错，从干净的环境再跑一次。单元测试只覆盖设计者想到的情况，工程师还要审查程序能否满足真实要求。即便如此，可重复的测试已经能给下一轮修改提供反馈。

现实中的试错会留下痕迹。夹爪一旦抓错毛巾一角，布就可能滑到桌下。要比较下一次尝试，往往得捡回来，重新摊在指定的地方。仿真能减少这类准备工作，研究人员还可以改变虚拟环境里的摩擦和物体参数，让模型在多种条件下练习。至于换成潮湿的布料，或者夹爪接触的角度变了，动作还能不能成功，要回到实体环境验证。已有研究把仿真学到的折叠动作转移到了实体机器人上，所检验的是明确定义的毛巾折叠和挂布任务。 [布料操作的仿真与实机实验](https://arxiv.org/abs/1806.07851) · [机器人仿真训练综述](https://www.frontiersin.org/journals/robotics-and-ai/articles/10.3389/frobt.2022.799893/full)

<figure>
  <a href="/images/personal/ai-and-household-robots/cloth-folding.webp"><img src="/images/personal/ai-and-household-robots/cloth-folding.webp" width="1280" height="714" loading="lazy" decoding="async" alt="两只机械臂从两侧夹住一小块布料，布料中间向下弯折。" /></a>
  <figcaption>根特大学的折布实验用两只机械臂夹住装有传感器的布料，实验台上的动作范围事先受到限制。<a href="https://www.mdpi.com/2076-3417/10/12/4088">Andreas Verleysen 等人的论文图 4</a>，<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>，缩放并转为 WebP。</figcaption>
</figure>

到了交付阶段，这个差别仍然存在。一项软件功能能经网络送到已有电脑上，增加用户主要需要算力和服务支持。每多交付一台机器人，就要再造一套硬件，安排运输和维修。在工厂，两条相似的产线可以沿用同一种工装。家庭里，柜门的开合方向、杯子的位置乃至有没有人在旁边，都可能改变动作。同样是演示过一次的能力，做到每天可靠运行，还要花不同的工夫。

<figure>
  <img src="/images/personal/ai-and-household-robots/roomba-home-floor-robot.webp" width="1400" height="935" alt="家用地面清洁机器人 iRobot Roomba 实物，展示消费级家用机器人须逐台制造、运输并适应多样化真实家居环境的硬件门槛。" loading="lazy" decoding="async" />
  <figcaption>家用扫地机器人（iRobot Roomba）：不同于可经互联网瞬间触达亿万终端的纯软件，面向家庭的机器人不仅要逐台制造与维护实体硬件，还须面对千差万别的非标准化家居环境。摄影：Kārlis Dambrāns，来源 Wikimedia Commons，CC BY 2.0。</figcaption>
</figure>

## 看懂指令以后，还得让手跟上

2023 年发表的 RT-2 研究，把网页图文和实体机器人的操作示范一起用于训练。模型能根据图像和文字指令选择物体，再把从示范中学过的抓取、搬放动作应用到新的指令上。研究项目展示了一条指令，让机器人拿起代表已经灭绝的动物的物件，最后夹起的是玩具恐龙。识别恐龙和理解指令，能帮它选对目标。如何稳稳夹住玩具，还要靠已经学到的操作。论文把这种收益限定在实验中的动作范围内。 [RT-2 论文](https://proceedings.mlr.press/v229/zitkovich23a.html) · [研究团队的演示](https://robotics-transformer2.github.io/)

这也给职业比较划了一条界线。程序员有些工作可以拆成函数、样例和测试，还有些工作依赖需求澄清和对后果的判断。水管工可以让软件帮忙写报价，到了现场仍要面对锈住的接头和难以伸手的角落。国际劳工组织按任务分析生成式人工智能对职业的影响，职业中有哪些工作会变化，取决于它是怎样由不同任务组成的。用学历或体力消耗给职业排一个自动化先后次序，很容易漏掉这些差别。 [国际劳工组织的职业暴露研究](https://www.ilo.org/publications/generative-ai-and-jobs-refined-global-index-occupational-exposure)

回看那张倒咖啡的照片，贝蒂·迈拉直到最后还托着杯碟。她做的那部分很不起眼，却替机器确定了杯口的位置。到了陌生厨房，这份工作也交给了机器人。衡量它是否学会一件家务，可以先看看演示里那双人手还在做什么。

## 参考资料

- 亨利·福特博物馆与斯坦福研究所关于早期机器人的资料。[首台投产的 Unimate](https://www.thehenryford.org/collections/explore/artifact/183434) · [Shakey 技术报告](https://www.sri.com/publication/artificial-intelligence-pubs/shakey-the-robot-pub/)
- 汉斯·莫拉维克，1988 年出版的《心智之子》。[卡内基梅隆大学机器人研究所书目](https://publications.ri.cmu.edu/mind-children-the-future-of-robot-and-human-intelligence)
- 欧洲核子研究中心的万维网简史与 Mark Chen 等人关于代码生成的论文。[万维网简史](https://home.cern/science/computing/the-birth-of-the-web/short-history-web/) · [Codex，2021 年](https://arxiv.org/abs/2107.03374)
- 肯·戈德堡的机器人数据评论与仿真到实机的布料操作实验。[机器人数据缺口，2025 年](https://doi.org/10.1126/scirobotics.aea7390) · [从仿真到实机的布料操作，2018 年](https://arxiv.org/abs/1806.07851)
- RT-2 团队与国际劳工组织的研究，分别讨论机器人动作迁移与职业中的任务变化。[RT-2，2023 年](https://proceedings.mlr.press/v229/zitkovich23a.html) · [职业暴露指数，2025 年](https://www.ilo.org/publications/generative-ai-and-jobs-refined-global-index-occupational-exposure)
