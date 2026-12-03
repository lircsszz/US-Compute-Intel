"""Seed sources, policies and a small set of verified launch items."""
from __future__ import annotations

import sqlite3

from app import db
from app.ingest import insert_item, sync_sources
from app.utils import json_dumps, make_fingerprint, utc_now_iso

POLICIES = [
    {
        "title": "America's AI Action Plan",
        "jurisdiction": "联邦",
        "policy_type": "战略/行动计划",
        "status": "已发布，执行中",
        "status_date": "2025-07-23",
        "summary": "白宫发布三大支柱、90多项联邦行动，明确加速创新、建设美国AI基础设施、主导国际AI外交与安全，并要求加快数据中心和半导体设施审批。",
        "source_name": "White House",
        "source_url": "https://www.whitehouse.gov/articles/2025/07/white-house-unveils-americas-ai-action-plan/",
        "verification_status": "已核验",
    },
    {
        "title": "EO 14320: Promoting the Export of the American AI Technology Stack",
        "jurisdiction": "联邦",
        "policy_type": "行政令",
        "status": "生效",
        "status_date": "2025-07-23",
        "summary": "建立美国AI出口计划，推动硬件、模型、软件、标准和治理模式的全栈打包出口，减少盟友对竞争对手技术的依赖。",
        "source_name": "White House",
        "source_url": "https://www.whitehouse.gov/presidential-actions/2025/07/promoting-the-export-of-the-american-ai-technology-stack/",
        "verification_status": "已核验",
    },
    {
        "title": "Ratepayer Protection Pledge",
        "jurisdiction": "联邦/自愿",
        "policy_type": "企业自愿承诺",
        "status": "已签署",
        "status_date": "2026-03-04",
        "summary": "亚马逊、谷歌、Meta、微软、OpenAI、Oracle和xAI承诺自建、自带或购买电力，承担数据中心并网升级成本，并与各州和公用事业公司谈判独立费率。",
        "source_name": "White House",
        "source_url": "https://www.whitehouse.gov/fact-sheets/2026/03/fact-sheet-president-donald-j-trump-advances-energy-affordability-with-the-ratepayer-protection-pledge",
        "verification_status": "已核验",
    },
    {
        "title": "EO 14365: Ensuring a National Policy Framework for AI",
        "jurisdiction": "联邦",
        "policy_type": "行政令",
        "status": "生效，面临州级诉讼风险",
        "status_date": "2025-12-11",
        "summary": "要求司法部设立AI诉讼工作组挑战州级AI法，以BEAD宽带资金为杠杆，指示FTC/FCC采取行动，并推动国会通过统一联邦框架。",
        "source_name": "White House",
        "source_url": "https://www.whitehouse.gov/fact-sheets/2025/12/fact-sheet-president-donald-j-trump-ensures-a-national-policy-framework-for-artificial-intelligence/",
        "verification_status": "已核验",
    },
    {
        "title": "H.R. 9340: Ratepayer Protection Act",
        "jurisdiction": "联邦",
        "policy_type": "法案",
        "status": "众议院通过 417-3，参议院待审议",
        "status_date": "2026-09-16",
        "summary": "要求州公用事业委员会考虑标准，使100MW以上大型数据中心承担新增发电、输电和配电成本；保留各州设计具体费率和合同的权力。",
        "source_name": "Rep. Brian Fitzpatrick",
        "source_url": "https://fitzpatrick.house.gov/2026/9/fitzpatrick-led-effort-to-shield-ratepayers-from-data-center-costs-passes-house",
        "verification_status": "已核验",
    },
    {
        "title": "S.4214: Artificial Intelligence Data Center Moratorium Act",
        "jurisdiction": "联邦",
        "policy_type": "法案",
        "status": "已提出，未表决",
        "status_date": "2026-03-25",
        "summary": "要求在新AI安全立法出台前暂停新建AI数据中心，并限制向缺乏AI保护的国家出口AI芯片。",
        "source_name": "Sen. Bernie Sanders",
        "source_url": "https://www.sanders.senate.gov/in-the-news/bernie-sanders-and-aoc-introduce-bill-to-pause-building-of-new-datacenters/",
        "verification_status": "已核验",
    },
    {
        "title": "H.R. 9442: AI Data Center Moratorium Act",
        "jurisdiction": "联邦",
        "policy_type": "法案",
        "status": "已提出，未表决",
        "status_date": "2026-06-24",
        "summary": "在AI安全立法出台前暂停新建或升级AI数据中心；由Ocasio-Cortez等进步派议员提出。",
        "source_name": "GovInfo",
        "source_url": "https://www.govinfo.gov/content/pkg/BILLS-119hr9442ih/xml/BILLS-119hr9442ih.xml",
        "verification_status": "已核验",
    },
    {
        "title": "OBBBA 州级AI监管暂停条款",
        "jurisdiction": "联邦",
        "policy_type": "立法修正",
        "status": "参议院 99-1 删除",
        "status_date": "2025-07-01",
        "summary": "2025年预算协调法案曾试图加入10年（后缩短为5年）州级AI监管暂停条款，参议院以99-1删除；17位共和党州长和40位州检察长曾公开反对。",
        "source_name": "U.S. Senate Commerce Committee",
        "source_url": "https://www.commerce.senate.gov/press/dem/release/senate-strikes-ai-moratorium-from-budget-reconciliation-bill-in-overwhelming-99-1-vote-2025-7/",
        "verification_status": "已核验",
    },
    {
        "title": "2026年先进计算芯片232关税公告",
        "jurisdiction": "联邦",
        "policy_type": "总统公告/关税",
        "status": "生效",
        "status_date": "2026-01-14",
        "summary": "依据232条款对英伟达H200、AMD MI325X等先进计算芯片征收25%关税，作为允许对华销售安排的一部分；保留进一步扩大半导体关税的可能。",
        "source_name": "White House",
        "source_url": "https://www.whitehouse.gov/fact-sheets/2026/01/fact-sheet-president-donald-j-trump-takes-action-on-certain-advanced-computing-chips-to-protect-americas-economic-and-national-security/",
        "verification_status": "已核验",
    },
    {
        "title": "纽约州第62号行政令：数据中心暂停",
        "jurisdiction": "纽约州",
        "policy_type": "州行政令",
        "status": "生效",
        "status_date": "2026-07-14",
        "summary": "纽约州长Hochul对50MW以上数据中心的环境许可实施一年暂停；此前州议会通过的法案门槛为20MW，州长未签署该法案。",
        "source_name": "The AI Counsel",
        "source_url": "https://theaicounsel.net/wp-content/uploads/2026/08/08_26_permanent.pdf",
        "verification_status": "待核验",
    },
]


def _item(
    *,
    title: str,
    url: str,
    published_at: str,
    category: str,
    source_name: str,
    summary_zh: str,
    tags: list[str],
    entities: list[str] | None = None,
    state: str | None = None,
    amount: str | None = None,
    mw: float | None = None,
    status: str | None = None,
    verification_status: str = "verified",
    source_id: str = "seed",
) -> dict:
    entities = entities or []
    fingerprint = make_fingerprint(title, state, entities[0] if entities else None, published_at)
    return {
        "canonical_url": url.rstrip("/"),
        "url": url,
        "title": title,
        "original_title": title,
        "source_name": source_name,
        "source_id": source_id,
        "published_at": published_at,
        "fetched_at": utc_now_iso(),
        "category": category,
        "tags": json_dumps(tags),
        "entities": json_dumps(entities),
        "state": state,
        "amount": amount,
        "mw": mw,
        "status": status,
        "confidence": 0.9 if verification_status == "verified" else 0.6,
        "verification_status": verification_status,
        "summary_zh": summary_zh,
        "summary_method": "manual",
        "raw_summary": "",
        "fingerprint": fingerprint,
        "related_sources": json_dumps([{"name": source_name, "url": url, "source_id": source_id}]),
    }


SEED_ITEMS = [
    _item(
        title="White House Unveils America's AI Action Plan",
        url="https://www.whitehouse.gov/articles/2025/07/white-house-unveils-americas-ai-action-plan/",
        published_at="2025-07-23T12:00:00+00:00",
        category="policy",
        source_name="White House",
        summary_zh="白宫发布《美国AI行动计划》，提出加速创新、建设AI基础设施、主导国际AI外交与安全三大支柱，包含90多项联邦行动，并明确加快数据中心和半导体设施审批。",
        tags=["policy", "project", "chip"],
        status="announced",
    ),
    _item(
        title="Trump Signs EO 14365: Ensuring a National Policy Framework for AI",
        url="https://www.whitehouse.gov/fact-sheets/2025/12/fact-sheet-president-donald-j-trump-ensures-a-national-policy-framework-for-artificial-intelligence/",
        published_at="2025-12-11T18:00:00+00:00",
        category="policy",
        source_name="White House",
        summary_zh="白宫签署行政令，要求司法部设立AI诉讼工作组挑战州级AI法，以BEAD宽带资金为杠杆，并推动国会通过统一联邦框架。",
        tags=["policy", "risk"],
        status="approved",
    ),
    _item(
        title="Ratepayer Protection Act Passes House 417-3",
        url="https://fitzpatrick.house.gov/2026/9/fitzpatrick-led-effort-to-shield-ratepayers-from-data-center-costs-passes-house",
        published_at="2026-09-16T20:00:00+00:00",
        category="policy",
        source_name="Rep. Brian Fitzpatrick",
        summary_zh="美国众议院以417-3通过《电费纳税人保护法》，要求100MW以上大型数据中心承担新增发电、输电和配电成本，同时保留各州设计具体费率的权力。",
        tags=["policy", "project", "power"],
        mw=100,
        status="approved",
    ),
    _item(
        title="Seven AI Giants Sign Ratepayer Protection Pledge",
        url="https://www.whitehouse.gov/fact-sheets/2026/03/fact-sheet-president-donald-j-trump-advances-energy-affordability-with-the-ratepayer-protection-pledge",
        published_at="2026-03-04T15:00:00+00:00",
        category="power",
        source_name="White House",
        summary_zh="亚马逊、谷歌、Meta、微软、OpenAI、Oracle和xAI签署自愿承诺，承诺自建、自带或购买电力，并承担数据中心并网升级成本。",
        tags=["power", "company", "project"],
        entities=["Amazon", "Google", "Meta", "Microsoft", "OpenAI", "Oracle", "xAI"],
        status="announced",
    ),
    _item(
        title="Schumer Unveils Senate Democrats' Five-Point Energy Cost Agenda",
        url="https://www.democrats.senate.gov/news/press-releases/transcript-leader-schumer-unveils-democrats-agenda-to-cut-americans-energy-costs_as-trump-sends-prices-soaring",
        published_at="2026-03-25T16:00:00+00:00",
        category="policy",
        source_name="Senate Democratic Caucus",
        summary_zh="参议院民主党领袖舒默提出降低能源成本五点议程，包括扩大清洁能源、简化许可、升级电网与储能、要求数据中心支付公平份额、加强消费者保护。",
        tags=["policy", "power"],
        status="announced",
    ),
    _item(
        title="Sanders and Ocasio-Cortez Introduce AI Data Center Moratorium Bill",
        url="https://www.sanders.senate.gov/in-the-news/bernie-sanders-and-aoc-introduce-bill-to-pause-building-of-new-datacenters/",
        published_at="2026-03-25T14:00:00+00:00",
        category="policy",
        source_name="Sen. Bernie Sanders",
        summary_zh="参议员桑德斯和众议员奥卡西奥-科尔特斯分别提出法案，要求在新AI安全立法出台前暂停新建AI数据中心，并限制向缺乏AI保护的国家出口芯片。",
        tags=["policy", "risk", "chip"],
        status="proposed",
    ),
    _item(
        title="Trump Imposes 25% Tariff on Certain Advanced Computing Chips",
        url="https://www.whitehouse.gov/fact-sheets/2026/01/fact-sheet-president-donald-j-trump-takes-action-on-certain-advanced-computing-chips-to-protect-americas-economic-and-national-security/",
        published_at="2026-01-14T20:00:00+00:00",
        category="chip",
        source_name="White House",
        summary_zh="白宫依据232条款对英伟达H200、AMD MI325X等先进计算芯片征收25%关税，作为允许对华销售安排的一部分，同时保留进一步扩大半导体关税的可能。",
        tags=["chip", "policy"],
        entities=["Nvidia", "AMD"],
        status="approved",
    ),
    _item(
        title="DOE Orders Indiana Coal Plants to Stay Online for Grid Reliability",
        url="https://www.energy.gov/articles/trump-administration-moves-keep-indiana-coal-plants-operating-support-grid-reliability",
        published_at="2026-09-19T13:00:00+00:00",
        category="power",
        source_name="U.S. Department of Energy",
        summary_zh="美国能源部发布紧急命令，要求印第安纳州两座原定2025年底退役的燃煤电厂继续运行，以保障中西部电网可靠性。",
        tags=["power", "policy"],
        state="IN",
        status="approved",
    ),
    _item(
        title="New York Data Centers Request More Than 9,000 MW",
        url="https://lawler.house.gov/news/documentsingle.aspx?DocumentID=6481",
        published_at="2026-09-16T18:00:00+00:00",
        category="project",
        source_name="Rep. Mike Lawler",
        summary_zh="据纽约州众议员Lawler办公室引述，寻求接入纽约电网的数据中心已申请超过9,000MW新增用电；同期纽约州正推进数据中心暂停令。",
        tags=["project", "power", "risk"],
        state="NY",
        mw=9000,
        status="announced",
        verification_status="pending",
    ),
    _item(
        title="New York Governor Orders One-Year Data Center Moratorium Above 50 MW",
        url="https://theaicounsel.net/wp-content/uploads/2026/08/08_26_permanent.pdf",
        published_at="2026-07-14T12:00:00+00:00",
        category="risk",
        source_name="The AI Counsel",
        summary_zh="纽约州议会通过含1年、20MW以上暂停令的法案后，州长Hochul未签署，改以行政令62号实施1年、50MW以上暂停，门槛较法案更窄。",
        tags=["risk", "policy", "project"],
        state="NY",
        mw=50,
        status="paused",
        verification_status="pending",
    ),
]


def seed_policies(conn: sqlite3.Connection) -> int:
    existing = conn.execute("SELECT COUNT(*) AS count FROM policies").fetchone()["count"]
    if existing:
        return 0
    now = utc_now_iso()
    for policy in POLICIES:
        conn.execute(
            """
            INSERT INTO policies (
                title, jurisdiction, policy_type, status, status_date, summary,
                source_name, source_url, last_checked, verification_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                policy["title"],
                policy["jurisdiction"],
                policy["policy_type"],
                policy["status"],
                policy["status_date"],
                policy["summary"],
                policy["source_name"],
                policy["source_url"],
                now,
                policy["verification_status"],
            ),
        )
    conn.commit()
    return len(POLICIES)


def seed_items(conn: sqlite3.Connection) -> int:
    existing = conn.execute("SELECT COUNT(*) AS count FROM items").fetchone()["count"]
    if existing:
        return 0
    for item in SEED_ITEMS:
        insert_item(conn, item)
    conn.commit()
    return len(SEED_ITEMS)




THINK_TANK_SEED_ITEMS = [
    _item(
        title="AI's Power Requirements Under Exponential Growth: Extrapolating AI Data Center Power Demand",
        url="https://www.rand.org/pubs/research_reports/RRA3572-1.html",
        published_at="2025-01-28T12:00:00+00:00",
        category="power",
        source_name="RAND Corporation",
        source_id="thinktank_rand",
        summary_zh="兰德公司测算AI算力指数级扩张下的电力需求：2027年全球AI数据中心电力需求将达68 GW，2028年单体训练集群可达1 GW、2030年或达8 GW，指出美国电网与审批瓶颈可能迫使算力设施外迁。",
        tags=["power", "project", "policy"],
        mw=68000,
        verification_status="pending",
    ),
    _item(
        title="New Export Controls on Remote Access: The Implications for Industry and Competition with China",
        url="https://www.csis.org/analysis/new-export-controls-remote-access-implications-industry-and-competition-china",
        published_at="2026-11-18T12:00:00+00:00",
        category="chip",
        source_name="CSIS",
        source_id="thinktank_csis",
        summary_zh="CSIS分析美国商务部BIS最新临时最终规则（IFR）：正式取代AI扩散规则，将先进GPU与服务器出口许可扩大至印尼、马来西亚、新加坡、泰国和巴西，并对中国等实体远程租用海外云端算力实施全球许可管制。",
        tags=["chip", "policy"],
        entities=["Nvidia"],
        verification_status="pending",
    ),
    _item(
        title="AI and Compute: How Much Longer Can Computing Power Drive Artificial Intelligence Progress?",
        url="https://cset.georgetown.edu/publication/ai-and-compute/",
        published_at="2022-01-15T12:00:00+00:00",
        category="chip",
        source_name="CSET",
        source_id="thinktank_cset",
        summary_zh="乔治城大学CSET探讨算力扩展推动AI进步的可持续性，分析硬件成本、芯片效率趋势及国家AI研究资源（NAIRR）等公共算力基础设施政策选择。",
        tags=["chip", "policy"],
        verification_status="pending",
    ),
    _item(
        title="American AI Companies Can't Get Enough Chips",
        url="https://www.cnas.org/publications/reports/american-ai-companies-cant-get-enough-chips",
        published_at="2026-05-01T12:00:00+00:00",
        category="chip",
        source_name="CNAS",
        source_id="thinktank_cnas",
        summary_zh="新美国安全中心（CNAS）报告指出2026年逻辑晶圆、HBM内存与台积电CoWoS先进封装产能紧张使芯片成为AI算力扩张的关键瓶颈，并建议国会提高NAIRR公共算力补贴。",
        tags=["chip", "company", "policy"],
        entities=["TSMC", "Microsoft", "OpenAI", "Google"],
        verification_status="pending",
    ),
    _item(
        title="What Huawei's Horinger data center reveals about China's compute gap",
        url="https://epochai.substack.com/p/what-huaweis-horinger-data-center",
        published_at="2026-11-12T12:00:00+00:00",
        category="project",
        source_name="Epoch AI",
        source_id="thinktank_epoch_ai",
        summary_zh="Epoch AI基于卫星影像与数据中心数据库对比中美算力基础设施，指出美国领先AI数据中心单位功耗算力密度约高出2.5倍，头部集群已突破1,000 MW。",
        tags=["project", "power", "chip"],
        entities=["SpaceX", "xAI"],
        mw=1000,
        verification_status="pending",
    ),
    _item(
        title="Compute in America: Building Next-Gen AI Infrastructure at Home",
        url="https://ifp.org/compute-in-america/",
        published_at="2024-06-10T12:00:00+00:00",
        category="power",
        source_name="Institute for Progress",
        source_id="thinktank_ifp",
        summary_zh="进步研究所（IFP）系列报告系统拆解美国本土建设新一代AI数据中心的路径，提出“5年内建成5 GW算力集群”的政策路线图，重点聚焦表后发电（behind-the-meter）与安全防护。",
        tags=["power", "project", "policy"],
        mw=5000,
        verification_status="pending",
    ),
    _item(
        title="How to bridge the global AI divide",
        url="https://www.brookings.edu/articles/how-to-bridge-the-global-ai-divide/",
        published_at="2026-06-08T12:00:00+00:00",
        category="project",
        source_name="Brookings Institution",
        source_id="thinktank_brookings",
        summary_zh="布鲁金斯学会分析全球AI算力高度集中趋势：全球仅32个国家拥有专用AI数据中心，在建的23 GW数据中心容量中约75%位于美国，并探讨能源、GPU与基础设施投资格局。",
        tags=["project", "power", "policy"],
        mw=23000,
        verification_status="pending",
    ),
    _item(
        title="The Compute Coalition: How to Build the Future of AI in the Free World",
        url="https://carnegieendowment.org/research/2026/06/the-compute-coalition-how-to-build-the-future-of-ai-in-the-free-world",
        published_at="2026-06-08T12:00:00+00:00",
        category="power",
        source_name="Carnegie Endowment",
        source_id="thinktank_carnegie",
        summary_zh="卡内基国际和平研究院量化建模指出“通电时间（time-to-power）”是AI数据中心竞争力的首要决定因素：100 MW数据中心每延期一年将损失约5.5亿美元全生命周期价值，超过电价翻倍的影响。",
        tags=["power", "project", "company"],
        entities=["Nvidia"],
        amount="$550M",
        mw=100,
        verification_status="pending",
    ),
    _item(
        title="AI Index Report 2026: Compute, Data Centers, and Infrastructure",
        url="https://hai.stanford.edu/assets/files/ai_index_report_2026_chapter_1_research_development.pdf",
        published_at="2026-04-01T12:00:00+00:00",
        category="project",
        source_name="Stanford HAI",
        source_id="thinktank_stanford_hai",
        summary_zh="斯坦福HAI《2026年AI指数报告》指出2022年以来前沿模型训练算力年均增长约3.3倍，并系统梳理全球算力容量、数据中心电力规模、硬件供应链集中度及能耗影响。",
        tags=["project", "chip", "power"],
        verification_status="pending",
    ),
    _item(
        title="The Semiconductor and Data Center Boom Does Not Make a Manufacturing Rebound",
        url="https://itif.org/publications/2026/10/22/semiconductor-data-center-boom-does-not-make-manufacturing-rebound/",
        published_at="2026-10-22T12:00:00+00:00",
        category="company",
        source_name="ITIF",
        source_id="thinktank_itif",
        summary_zh="ITIF分析2026年美国资本开支结构：AI相关投资全年指向6,000亿美元（约占美国GDP的2%），数据中心建设年化节奏突破750亿美元，实质是一场算力、数字基建与电力系统的建设浪潮。",
        tags=["company", "project", "chip"],
        amount="$600B",
        verification_status="pending",
    ),
    _item(
        title="Truth and Trust in the AI Supply Chain",
        url="https://www.atlanticcouncil.org/in-depth-research-reports/issue-brief/supply-chain/",
        published_at="2026-06-01T12:00:00+00:00",
        category="policy",
        source_name="Atlantic Council",
        source_id="thinktank_atlantic_council",
        summary_zh="大西洋理事会专题报告梳理AI全栈供应链（先进半导体、网络设施、算力资源与数据中心）的外部依赖、出口管制博弈及美国AI行动计划对本土算力基础设施扩张的部署。",
        tags=["policy", "chip", "project"],
        verification_status="pending",
    ),
    _item(
        title="The Global AI Data Center Debate, Explained",
        url="https://www.cfr.org/articles/the-global-ai-data-center-debate-explained",
        published_at="2026-11-23T12:00:00+00:00",
        category="risk",
        source_name="Council on Foreign Relations",
        source_id="thinktank_cfr",
        summary_zh="美国外交关系协会（CFR）解析全球AI数据中心建设争议：对比传统CPU机房与高密度GPU数据中心的能耗与水耗差异，以及各国在快速审批与社区反对、电价压力之间的政策权衡。",
        tags=["risk", "project", "power"],
        verification_status="pending",
    ),
    _item(
        title="SCSP-Arm Position Paper: Data Centers and Future AI Compute Infrastructure",
        url="https://www.scsp.ai/wp-content/uploads/2025/10/SCSP-Arm-Position-Paper.pdf",
        published_at="2025-10-15T12:00:00+00:00",
        category="project",
        source_name="SCSP",
        source_id="thinktank_scsp",
        summary_zh="特别竞争研究项目（SCSP）联合立场报告评估美国AI算力基础设施演进，分析超大规模数据中心与边缘计算在下一代AI部署中的协同架构与战略竞争力。",
        tags=["project", "chip", "policy"],
        verification_status="pending",
    ),
    _item(
        title="Computing Power and the Governance of Artificial Intelligence",
        url="https://www.governance.ai/research-paper/computing-power-and-the-governance-of-artificial-intelligence",
        published_at="2024-02-14T12:00:00+00:00",
        category="policy",
        source_name="GovAI",
        source_id="thinktank_govai",
        summary_zh="牛津AI治理中心（GovAI）代表性算力治理报告提出算力具备“可监测、可排他、可量化”与供应链高度集中特征，系统评估政府通过算力追踪、补贴与硬件护栏治理AI的可行性与风险。",
        tags=["policy", "chip"],
        verification_status="pending",
    ),
    _item(
        title="Critical and Emerging Technologies Index: AI and Semiconductors",
        url="https://www.belfercenter.org/critical-emerging-tech-index",
        published_at="2025-06-05T12:00:00+00:00",
        category="chip",
        source_name="Harvard Belfer Center",
        source_id="thinktank_belfer",
        summary_zh="哈佛大学贝尔弗中心发布25国关键与新兴技术指数，量化评估中美欧在AI算力、半导体供应链关键瓶颈及技术生态上的实力对比，指出美国在算力与算法领先但仍依赖全球半导体产业链。",
        tags=["chip", "policy"],
        verification_status="pending",
    ),
    _item(
        title="AI, Semiconductors, Data Centers, Export Controls, and U.S.-China Tech Rivalry",
        url="https://www.hoover.org/research/articles-ai-semiconductors-data-centers-export-controls-cybersecurity-and-us-china-tech",
        published_at="2026-11-08T12:00:00+00:00",
        category="chip",
        source_name="Hoover Institution",
        source_id="thinktank_hoover",
        summary_zh="斯坦福大学胡佛研究所跟踪中美科技竞争中的芯片出口管制、亚洲数据中心算力绕道、内存芯片紧缺及英伟达数据中心客户合规动向。",
        tags=["chip", "policy", "project"],
        entities=["Nvidia"],
        verification_status="pending",
    ),
    _item(
        title="The Biggest Casualty of the Nvidia Scandal Is China",
        url="https://www.aei.org/commentary/the-biggest-casualty-of-the-nvidia-scandal-is-china/",
        published_at="2026-12-03T10:00:00+00:00",
        category="chip",
        source_name="AEI",
        source_id="thinktank_aei",
        summary_zh="美国企业研究所（AEI）评论分析美国针对海外数据中心远程算力接入漏洞的新一轮芯片出口限制，认为该举措将显著收紧境外高算力GPU获取渠道。",
        tags=["chip", "policy"],
        entities=["Nvidia"],
        verification_status="pending",
    ),
    _item(
        title="Europe needs a strategy to close the artificial intelligence compute gap",
        url="https://www.bruegel.org/analysis/europe-needs-strategy-close-artificial-intelligence-compute-gap",
        published_at="2026-05-19T12:00:00+00:00",
        category="policy",
        source_name="Bruegel",
        source_id="thinktank_bruegel",
        summary_zh="欧洲布鲁盖尔研究所（Bruegel）分析全球AI算力差距与中美欧竞争格局，评估欧洲在高端芯片制造与主权云算力上的短板及产业政策选项。",
        tags=["policy", "chip"],
        entities=["Nvidia"],
        verification_status="pending",
    ),
    _item(
        title="AI water usage requires governments to rethink their approach to water",
        url="https://www.chathamhouse.org/2026/06/ai-water-usage-requires-governments-rethink-their-approach-water",
        published_at="2026-06-01T12:00:00+00:00",
        category="risk",
        source_name="Chatham House",
        source_id="thinktank_chatham_house",
        summary_zh="英国皇家国际事务研究所（Chatham House）聚焦AI数据中心冷却与半导体制造的水资源足迹，指出美国多地数据中心项目引发社区反对并呼吁建立闭环冷却与透明监管框架。",
        tags=["risk", "project", "power"],
        verification_status="pending",
    ),
    _item(
        title="Securing AI compute: Government policy approaches",
        url="https://www.oecd.org/en/publications/securing-ai-compute_7f96dc99-en/full-report.html",
        published_at="2026-10-13T12:00:00+00:00",
        category="policy",
        source_name="OECD",
        source_id="thinktank_oecd",
        summary_zh="经合组织（OECD）全面梳理46个成员及欧盟的国家AI算力保障政策，包括资本动员、公共算力采购、半导体补贴、选址审批改革与能效标准。",
        tags=["policy", "project", "chip"],
        verification_status="pending",
    ),
]


def seed_think_tank_items(conn: sqlite3.Connection) -> int:
    inserted = 0
    for item in THINK_TANK_SEED_ITEMS:
        exists = conn.execute(
            "SELECT id FROM items WHERE canonical_url = ?",
            (item["canonical_url"],),
        ).fetchone()
        if exists:
            continue
        insert_item(conn, item)
        inserted += 1
    # Refresh item counts for think tank sources so /sources reflects seeded reports
    now = utc_now_iso()
    for item in THINK_TANK_SEED_ITEMS:
        sid = item["source_id"]
        count = conn.execute(
            "SELECT COUNT(*) AS count FROM items WHERE source_id = ?", (sid,)
        ).fetchone()["count"]
        conn.execute(
            """
            UPDATE sources
            SET item_count = ?,
                last_status = COALESCE(last_status, 'ok'),
                last_fetch_at = COALESCE(last_fetch_at, ?)
            WHERE id = ?
            """,
            (count, now, sid),
        )
    conn.commit()
    return inserted


def seed_all() -> dict:
    db.init_db()
    conn = db.get_conn()
    try:
        sync_sources(conn)
        policies = seed_policies(conn)
        items = seed_items(conn)
        think_tank_items = seed_think_tank_items(conn)
        return {"policies": policies, "items": items, "think_tank_items": think_tank_items}
    finally:
        conn.close()


if __name__ == "__main__":
    print(seed_all())