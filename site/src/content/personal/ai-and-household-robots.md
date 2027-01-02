---
title: "From Pouring Coffee to Writing Code"
description: "Early industrial arms, Deep Blue, the Web, and robots that fold towels show how data, feedback, and deployment shaped two paths to automation."
date: 2026-12-15T03:46:42Z
category: history-talks
lang: en
socialTitle: "From Pouring Coffee to Writing Code"
socialDescription: "Why software AI spread faster than general household robots."
socialCover:
  src: /images/personal/ai-and-household-robots/unimate-coffee.webp
  crop: [0, 0.07, 1, 0.79]
  fit: cover
tags: [history, history-of-computing, artificial-intelligence, robotics]
draft: false
---

In 1967, at a demonstration at the Biltmore Hotel in Los Angeles, Betty Myrah held out a cup and saucer while a machine called Unimate poured her coffee. In the photograph, she only has to hold the cup beneath the spout. The arm takes care of the pour. Six years earlier, General Motors had installed the first industrial robot of that series on a production line to remove parts from a die casting press. The same kind of machine could work in a factory and serve coffee for an audience. Send it into an unfamiliar kitchen to find a cup, pour coffee, and clear the counter, and its engineers faced a different problem. [Demonstration photograph and archival description](https://commons.wikimedia.org/wiki/File:Unimate_pouring_coffee_for_a_woman_at_Biltmore_Hotel,_1967.jpg) · [The Henry Ford collection record](https://www.thehenryford.org/collections/explore/artifact/183434)

Decades later, models that generate programs have reached users over the network. A machine that works on its own in different kitchens has to understand each room and carry out the right motions. Industrial robots had an early lead. The two paths later diverged in part because of the ways their tasks could be recorded, tested, and delivered.

<figure>
  <a href="/images/personal/ai-and-household-robots/unimate-coffee.webp"><img src="/images/personal/ai-and-household-robots/unimate-coffee.webp" width="1280" height="1179" loading="lazy" decoding="async" alt="Black and white photograph of Betty Myrah holding a cup beneath the coffee pot tipped by a robotic arm." /></a>
  <figcaption>Unimate pours coffee at the Biltmore Hotel in Los Angeles in 1967. Betty Myrah holds the cup beneath the spout. <a href="https://commons.wikimedia.org/wiki/File:Unimate_pouring_coffee_for_a_woman_at_Biltmore_Hotel,_1967.jpg">Frank Q. Brown, Los Angeles Times</a>, <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>, resized and converted to WebP, with a crop used for the share card.</figcaption>
</figure>

## Factories could fix the surroundings

A robot arm at a die casting station has a known starting point and destination. A part emerges in a predictable spot, the arm picks it up at a set time, and fixtures hold it in a position that is easy to grip. If something goes wrong, a worker can stop the line and investigate. Once the surroundings are arranged, hazardous or repetitive work can be broken into motions a machine can perform again and again. Factories were therefore among the first places where robot arms proved useful.

<figure>
  <img src="/images/personal/ai-and-household-robots/factory-welding-robot-workcell.webp" width="1400" height="1050" alt="Row of six-axis industrial welding robot arms operating inside a rigidly jigged automotive factory line." loading="lazy" decoding="async" />
  <figcaption>Six-axis industrial robot arms operating inside a structured factory production line: fixtures hold every workpiece at known coordinates and tolerances, eliminating the unpredictable clutter that stalls general-purpose home robots. Photo by Phasmatisnox via Wikimedia Commons, CC BY 3.0.</figcaption>
</figure>

Researchers also set out early to give machines some freedom to decide how to move. From 1966 to 1972, Stanford Research Institute built a wheeled robot called Shakey. Researchers could give it a goal such as pushing a block off a platform. A computer used information from its camera and other sensors to plan the action and direct the robot. The experimental rooms had ramps and recognizable blocks. The team could control what changed in that setting. Even there, reaching an object and recognizing it were two separate problems for the system to solve. [Stanford Research Institute technical report](https://www.sri.com/publication/artificial-intelligence-pubs/shakey-the-robot-pub/) · [Computer History Museum exhibit on Shakey](https://www.computerhistory.org/revolution/artificial-intelligence-robotics/13/289)

<figure style="max-width: 430px; margin-inline: auto;">
  <a href="/images/personal/ai-and-household-robots/shakey.webp"><img src="/images/personal/ai-and-household-robots/shakey.webp" width="733" height="1100" loading="lazy" decoding="async" alt="The wheeled Shakey robot on display in a museum case, with a camera assembly at the top." /></a>
  <figcaption>Shakey on display at the Computer History Museum, with a camera at the top and wheels at the base. <a href="https://commons.wikimedia.org/wiki/File:SRI_Shakey_robot,_1969,_Computer_History_Museum.jpg">Photograph by The wub</a>, <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>, resized and converted to WebP.</figcaption>
</figure>

## The chessboard already describes the world

In his 1988 book *Mind Children*, robotics researcher Hans Moravec observed that it was easier to get computers to do well on intelligence tests or at board games than to give them a small child's powers of perception and movement. The observation became known as Moravec's paradox. To a person, learning to play chess well seems much harder than reaching for a cup. When we pick up a cup, we use our eyes to locate it, feel for any slip, and adjust our grip as we go. We rarely think through those steps. A robot has to carry out each of them. [Moravec's *Mind Children*](https://publications.ri.cmu.edu/mind-children-the-future-of-robot-and-human-intelligence) · [Review of touch sensing and slip detection](https://ieeexplore.ieee.org/abstract/document/8453829/authors)

In 1997, IBM's Deep Blue defeated the reigning world chess champion Garry Kasparov in a match. It received a board position as data, with the identities and locations of the pieces and well defined rules for legal moves. The researchers could concentrate on searching possible positions. A robotic arm asked to play the same game on a physical board would also have to deal with pieces blocking one another from view, choose where to grip them, and set them down accurately. The rules settle only part of that task. [IBM's history of Deep Blue](https://www.ibm.com/history/deep-blue)

<figure style="max-width: 430px; margin-inline: auto;">
  <a href="/images/personal/ai-and-household-robots/deep-blue.webp"><img src="/images/personal/ai-and-household-robots/deep-blue.webp" width="734" height="1100" loading="lazy" decoding="async" alt="Black IBM Deep Blue computer cabinets on display at the Computer History Museum." /></a>
  <figcaption>IBM Deep Blue at the Computer History Museum. The computer received the board position as data and could devote its search to the moves on the board. <a href="https://commons.wikimedia.org/wiki/File:IBM_Deep_Blue_at_Computer_History_Museum_(9361685537).jpg">Photograph by Anton Chiang</a>, <a href="https://creativecommons.org/licenses/by/2.0/">CC BY 2.0</a>, resized and converted to WebP.</figcaption>
</figure>

## The Web built up material for machines to learn from

By the end of 1990, Tim Berners-Lee had the first World Wide Web server and browser running on a NeXT computer at CERN, the European particle physics laboratory. As the Web spread, programs, technical documentation, and forum discussions became available online. Developers wrote down inputs, solutions, and results to share code, explain errors, or document a change. Years later, those records could serve as training data. The 2021 Codex paper documents how researchers trained an existing language model further on public GitHub code, then used unit tests to evaluate the Python functions it generated. [CERN's short history of the Web](https://home.cern/science/computing/the-birth-of-the-web/short-history-web/) · [Codex research paper](https://arxiv.org/abs/2107.03374)

<figure>
  <a href="/images/personal/ai-and-household-robots/first-web-server.webp"><img src="/images/personal/ai-and-household-robots/first-web-server.webp" width="1280" height="960" loading="lazy" decoding="async" alt="The NeXT computer and monitor on display at CERN. A handwritten note on the case asks people to leave the machine running." /></a>
  <figcaption>The NeXT computer that Berners-Lee used as the first Web server. A note on its case warns people against turning it off. <a href="https://commons.wikimedia.org/wiki/File:First_Web_Server.jpg">Photograph by Coolcaesar</a>, <a href="https://creativecommons.org/licenses/by-sa/3.0/">CC BY-SA 3.0</a>, resized and converted to WebP.</figcaption>
</figure>

Videos of people folding laundry are available online too. A video can show a towel unfolding, but it usually gives only what the camera can see. Training a robot arm also calls for knowing where the gripper moved at that moment, which layer it caught, and where the fabric fell after the motion. Human fingers have a different shape from robot grippers, and the same towel may be wet or dry, thick or thin, or already creased. One useful kind of training record pairs images with the robot's own actions. This usually takes data collection on hardware or a simulator that can produce aligned records. In 2025, Berkeley roboticist Ken Goldberg discussed this gap. It concerns what each record contains and the work it takes to collect it. [Goldberg's editorial in *Science Robotics*](https://autolab.berkeley.edu/assets/publications/media/GOFE-Can-Close-the-100000-Year-Robot-Data-Gap-Science-Robotics-Aug-2025-scirobotics.aea7390.pdf)

## Every physical trial leaves the room changed

After a model generates a program, a compiler can check its syntax and a test suite can check outputs for known inputs. If a test fails, the system can save the error and run the program again from a clean environment. Unit tests cover the cases their authors thought to include. Engineers still review whether the program meets the actual requirements. Repeatable tests give them feedback for the next revision.

A failed trial with a real robot changes the scene. If the gripper picks up the wrong corner of a towel, the towel may slip off the table. To compare the next attempt, someone may have to pick it up and lay it out again. Simulation reduces some of that setup and lets researchers vary friction and other properties while the robot practices. Real hardware is still needed to verify how the movement works with damp material or a different angle of contact. Researchers have transferred folding motions learned in simulation to physical robots on defined tasks such as folding towels and draping fabric. [Fabric manipulation in simulation and on hardware](https://arxiv.org/abs/1806.07851) · [Review of robot training in simulated environments](https://www.frontiersin.org/journals/robotics-and-ai/articles/10.3389/frobt.2022.799893/full)

<figure>
  <a href="/images/personal/ai-and-household-robots/cloth-folding.webp"><img src="/images/personal/ai-and-household-robots/cloth-folding.webp" width="1280" height="714" loading="lazy" decoding="async" alt="Two robot arms grip opposite sides of a small piece of fabric, which folds downward in the middle." /></a>
  <figcaption>In a Ghent University folding experiment, two robot arms held a piece of fabric fitted with sensors. The setup restricted the range of motion. <a href="https://www.mdpi.com/2076-3417/10/12/4088">Figure 4 from Andreas Verleysen and colleagues</a>, <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>, resized and converted to WebP.</figcaption>
</figure>

The difference carries through to delivery. Software can reach computers already in use over a network. Adding customers mainly requires more computing capacity and support. Delivering another robot takes another set of hardware, shipping, and a way to maintain it. Two similar factory lines can use the same fixtures. In a home, the way a cupboard opens, the position of a cup, and the presence of a person nearby can all change the required motion. The work needed to turn a single demonstration into dependable daily service varies with those conditions.

<figure>
  <img src="/images/personal/ai-and-household-robots/roomba-home-floor-robot.webp" width="1400" height="935" alt="An autonomous iRobot Roomba floor-cleaning robot navigating a domestic floor, illustrating the specialized hardware constraints of consumer household robotics." loading="lazy" decoding="async" />
  <figcaption>A consumer floor-cleaning robot (iRobot Roomba); unlike pure software distributed instantaneously over the network, domestic robotics requires physical hardware manufacturing, maintenance, and reliable operation across millions of unstandardized rooms. Photo by Kārlis Dambrāns via Wikimedia Commons, CC BY 2.0.</figcaption>
</figure>

## Understanding the instruction is one part of the motion

The RT-2 study published in 2023 combined images and text from the Web with demonstrations collected on physical robots. The model could select an object from an image and a written command, then use movements it had learned for picking up and moving objects in response to unfamiliar instructions. In one demonstration, it was asked to pick up an object representing an extinct animal. It picked up a toy dinosaur. Recognizing the dinosaur and understanding the instruction helped it select the target. Holding it securely still depended on motions it had learned. The authors limited their claim to the kinds of physical actions covered by the experiments. [RT-2 paper](https://proceedings.mlr.press/v229/zitkovich23a.html) · [Research team's demonstrations](https://robotics-transformer2.github.io/)

The same distinction matters when comparing jobs. Some programming work can be expressed as functions, examples, and tests. Other work depends on clarifying requirements and judging consequences. A plumber can use software to draft an estimate and still face a corroded fitting in a corner that is hard to reach. The International Labour Organization studies exposure to generative AI by looking at the tasks inside an occupation. The parts of a job that change depend on how that job is put together. A ranking based on educational credentials or physical effort would miss those differences. [International Labour Organization study of occupational exposure](https://www.ilo.org/publications/generative-ai-and-jobs-refined-global-index-occupational-exposure)

Look again at the photograph of the coffee pour. Betty Myrah is still holding the cup and saucer. Her part looks incidental, but she put the opening right where the machine needed it. In an unfamiliar kitchen, the robot would have to do that work too. One way to judge whether it has learned a household task is to look for what the human hands in the demonstration are still doing.

## References

- The Henry Ford and Stanford Research Institute records on early robotics. [The first Unimate installed on a production line](https://www.thehenryford.org/collections/explore/artifact/183434) · [Shakey technical report](https://www.sri.com/publication/artificial-intelligence-pubs/shakey-the-robot-pub/)
- Hans Moravec, *Mind Children*, published in 1988. [Carnegie Mellon Robotics Institute book record](https://publications.ri.cmu.edu/mind-children-the-future-of-robot-and-human-intelligence)
- CERN's history of the Web and Mark Chen and colleagues' study of code generation. [A short history of the Web](https://home.cern/science/computing/the-birth-of-the-web/short-history-web/) · [Codex, 2021](https://arxiv.org/abs/2107.03374)
- Ken Goldberg's editorial on robot training data and experiments in transferring fabric manipulation from simulation to hardware. [The robot data gap, 2025](https://doi.org/10.1126/scirobotics.aea7390) · [Fabric manipulation from simulation to hardware, 2018](https://arxiv.org/abs/1806.07851)
- Research on how robots adapt learned motions and how generative AI affects tasks within jobs. [RT-2, 2023](https://proceedings.mlr.press/v229/zitkovich23a.html) · [Occupational exposure index, 2025](https://www.ilo.org/publications/generative-ai-and-jobs-refined-global-index-occupational-exposure)
