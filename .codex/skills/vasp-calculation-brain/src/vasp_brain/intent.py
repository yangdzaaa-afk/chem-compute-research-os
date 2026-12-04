"""Lightweight Chinese/English intent routing for VASP calculation questions.

The router is deliberately deterministic and dependency-free.  It does not
choose numerical values; it only expands user language into canonical
workflow/search terms and tells the caller which evidence card to read.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field, replace


@dataclass(frozen=True)
class IntentRoute:
    intent_id: str
    workflow: str
    query: str
    matched_phrases: tuple[str, ...] = ()
    references: tuple[str, ...] = ()
    related_workflows: tuple[str, ...] = ()
    version_sensitive: bool = False
    confidence: str = "low"
    evidence_bundles: tuple[dict, ...] = ()
    unknowns: tuple[str, ...] = ()
    objective: str = ""
    system_dimensionality: str = "unknown"
    task_semantics: dict = field(default_factory=dict)
    response_mode: str = "profile"


# Ordered from specific to general so that, for example, "SOC phonon" keeps
# the phonon route while still returning SOC as a search term.
_INTENTS: tuple[tuple[str, str, tuple[str, ...], tuple[str, ...], bool], ...] = (
    ("terminology_lookup", "knowledge", ("what is", "what does", "meaning of", "define", "是啥", "是什么", "什么意思", "什么叫", "術語解釋", "术语解释", "概念解释"), ("references/terminology.md",), False),
    ("teaching_why", "knowledge", ("why", "why do", "why does", "why should", "explain why", "为什么", "为什么要", "为什么先", "原因是什么", "背后原理"), ("references/teaching-cards.md", "references/terminology.md"), False),
    ("ionic_force_history", "convergence", ("最大力", "力波动", "力跳升", "力振荡", "受力回升", "force oscillation", "force oscillations", "force spike", "maximum force", "nonmonotonic force", "non-monotonic force"), ("references/evidence/ionic-force-history-diagnosis.md", "references/convergence.md", "references/reaction-state-audit.md"), True),
    ("evidence_integrity", "output_assessment", ("原子角色", "氧原子分组", "角色映射", "空集合", "空列表", "位移覆盖", "位移清单", "重复位移", "缺失位移", "atom role", "role mapping", "empty selection", "displacement coverage", "displacement ledger", "missing displacement", "duplicate displacement"), ("references/evidence/role-mapping-and-displacement-evidence.md", "references/evidence/partial-hessian-and-displacement-restart.md", "references/reaction-state-audit.md"), True),
    ("irc_path_validation", "advanced_md", ("intrinsic reaction coordinate", "intrinsic-reaction-coordinate", "irc_direction", "irccar", "irc_stop", "irc_vnorm0", "irc路径", "irc 双向", "irc终点", "irc 终点", "内禀反应坐标", "本征反应坐标"), ("references/evidence/irc-path-validation.md", "references/neb.md"), True),
    ("mlff_metadynamics_failure", "advanced_md", ("mlff metadynamics", "metadynamics mlff", "mlff metadyn", "mlff meta", "spilling factor 1", "spilling reaches 1", "sff=1", "sff 1", "元动力学 机器学习势", "元动力学 mlff", "元动力学 力场外推"), ("references/evidence/mlff-metadynamics-failure-boundaries.md", "references/evidence/vasp-mlff-production-gates.md"), True),
    ("committor_validation", "advanced_md", ("committor", "承诺概率", "承诺函数", "分界面验证", "分界面检验", "打靶轨迹", "shooting trajectories", "50:50", "50\uff1a50"), ("references/evidence/committor-dividing-surface-validation.md", "references/evidence/blue-moon-estimator-and-barrier.md"), False),
    ("infrequent_metadynamics_rates", "advanced_md", ("infrequent metadynamics", "infrequent metad", "imetad", "st-imetad", "低频元动力学", "稀疏元动力学", "元动力学速率", "首次通过时间", "first-passage", "first passage", "acceleration_rfile"), ("references/evidence/infrequent-metadynamics-rate-validation.md", "references/evidence/metadynamics-bias-and-reweighting.md"), True),
    ("hamiltonian_ti_audit", "advanced_md", ("hamiltonian ti", "hamiltonian thermodynamic integration", "coupling parameter", "lambda grid", "耦合参数", "耦合端点", "谐振参考", "谐波参考", "tilambda", "scalee", "dynmatfull", "hessemat", "ti端点", "ti 端点"), ("references/evidence/hamiltonian-ti-reference-and-endpoints.md", "references/evidence/free-energy-method-selection.md"), True),
    ("blue_moon_estimator", "advanced_md", ("blue moon", "blue-moon", "蓝月", "约束力积分", "平均约束力", "b_m>", "slow growth", "slow-growth", "慢增长", "increm", "fixman"), ("references/evidence/blue-moon-estimator-and-barrier.md", "references/advanced-workflows.md"), True),
    ("umbrella_validation", "advanced_md", ("umbrella", "伞形", "wham", "mbar", "窗口重叠", "hidden slow", "隐藏慢变量", "pmf coordinate", "pmf坐标", "反应坐标变换"), ("references/evidence/umbrella-overlap-and-cv-validation.md", "references/advanced-workflows.md"), False),
    ("metadynamics_reweighting", "advanced_md", ("metadynamics", "元动力学", "hillspot", "penaltypot", "well-tempered", "重加权", "reweighting"), ("references/evidence/metadynamics-bias-and-reweighting.md", "references/evidence/umbrella-overlap-and-cv-validation.md"), True),
    ("partial_hessian", "phonon", ("partial hessian", "partial-hessian", "局部频率", "部分hessian", "部分 hessian", "部分海森", "吸附物频率", "分子的频率", "位移续算", "频率续算", "displacement checkpoint", "笛卡尔掩码", "ibrion=5", "ibrion = 5"), ("references/evidence/partial-hessian-and-displacement-restart.md", "references/evidence/imaginary-phonon-diagnosis.md"), True),
    ("kinetic_claims", "free_energy", ("rate determining", "rate-determining", "rate control", "kinetic claim", "kinetic claims", "动力学结论", "动力学主张", "速控步", "速率控制", "决速步", "动力学速控", "总速率", "bep scaling", "势垒参考", "forward reverse barrier"), ("references/evidence/kinetic-claims-and-barrier-references.md",), True),
    ("coverage_energy", "surface", ("incremental adsorption", "differential adsorption", "average adsorption", "coverage dependence", "增量吸附能", "微分吸附能", "平均吸附能", "覆盖度依赖", "共吸附", "coadsorption"), ("references/evidence/coverage-and-adsorption-energy-definitions.md",), False),
    ("chemical_potential_limits", "defect", ("chemical potential limits", "competing phases", "化学势范围", "化学势边界", "竞争相", "凸包", "convex hull", "富氧条件", "dopant precipitation"), ("references/evidence/chemical-potential-phase-stability.md",), False),
    ("molecular_reference_ledger", "free_energy", ("molecular reference", "gas reference", "气相参考", "分子参考", "o2 correction", "co2 correction", "氧气修正", "二氧化碳修正", "重复加zpe", "重复加零点能", "频率简并", "简并峰", "frequency degeneracy", "borrowed frequencies"), ("references/evidence/molecular-reference-and-correction-ledger.md", "references/evidence/adsorption-thermochemistry-gates.md"), False),
    ("restart_state_provenance", "output_assessment", ("magnetic restart", "磁性续算", "磁性重启", "istart=2", "istart 2", "md chgcar", "md后能带", "抽帧能带", "lmaxmix producer", "lmaxmix生成端"), ("references/evidence/restart-state-provenance.md",), True),
    ("generated_input_audit", "input_audit", ("auto_ismear", "auto_ispin", "vasp_incar_updates", "参数被覆盖", "自动修复参数", "生成器覆盖", "custodian handler", "input generator override", "quacc", "ASE", "ase", "input snapshot", "result lineage", "recovery provenance", "preset precedence", "co-pilot", "effective incar", "automatic mutation", "ASE directory", "restart directory", "stale output"), ("references/evidence/generated-input-and-recovery-audit.md", "references/evidence/quacc-result-snapshot-provenance.md", "references/evidence/quacc-effective-input-precedence.md", "references/evidence/custodian-recovery-protocol-drift.md", "references/evidence/ase-vasp-directory-restart-boundary.md"), True),
    ("density_difference", "output_assessment", ("差分电荷密度", "电荷密度差分", "charge density difference", "density subtraction", "chgcar subtraction"), ("references/evidence/density-difference-and-electrode-ensemble.md",), True),
    ("electrode_ensemble", "solvation", ("恒电位", "恒电荷", "constant potential", "constant charge", "cp-vasp", "cpvasp"), ("references/evidence/density-difference-and-electrode-ensemble.md", "references/advanced-workflows.md", "references/evidence/implicit-interface-model-validation.md"), True),
    ("volume_relaxation_audit", "relax_static", ("volume relaxation", "variable-cell", "eos minimum", "enmax=240", "体积优化", "变胞优化", "普莱应力", "pulay stress"), ("references/evidence/volume-relaxation-example-audit.md", "references/evidence/elastic-and-pulay-stress.md", "references/evidence/restart-state-provenance.md"), True),
    ("input_audit", "input_audit", ("input consistency", "input audit", "input files", "incar poscar kpoints potcar", "poscar potcar", "potcar functional", "pseudopotential", "paw potential", "titel", "lexch", "输入检查", "输入文件", "输入一致性", "文件配对", "结构输入", "potcar顺序", "赝势来源", "赝势家族"), ("references/fundamentals.md", "references/input-consistency.md", "references/evidence/paw-functional-provenance.md"), True),
    ("electronic_settings", "electronic_settings", ("electronic free energy", "metallic free energy", "energy without entropy", "entropy t*s", "smearing", "ismear", "sigma", "efermi", "midgap", "how to choose smearing", "电子自由能", "金属自由能", "电子展宽", "展宽", "展宽怎么选", "展宽参数", "费米能级", "中间带隙"), ("references/fundamentals.md", "references/convergence.md", "references/evidence/free-energy-method-selection.md", "references/evidence/smearing-and-fermi-level-selection.md"), True),
    ("static_energy", "static_energy", ("static calculation", "static energy", "single point", "single-point", "single-point calculation", "单点", "单点计算", "单点能", "静态能", "静态计算"), ("references/fundamentals.md", "references/workflow-routing.md", "references/convergence.md"), True),
    ("hybrid", "hybrid", ("hybrid functional", "hybrid band", "hybrid band structure", "hse", "hse06", "pbe0", "混合泛函", "杂化泛函"), ("references/fundamentals.md", "references/gw-bse-nmr-xas.md", "references/evidence/hybrid-band-restart.md", "references/vasp-version-matrix.json"), True),
    ("version_diagnostics", "version_diagnostics", ("known issue", "known issues", "changelog", "version compatibility", "version bug", "版本兼容", "版本问题", "版本差异", "已知问题", "版本报错"), ("references/vasp-version-matrix.json", "references/evidence/vasp-known-issues-2026-boundaries.md"), True),
    ("output_assessment", "output_assessment", ("result assessment", "output assessment", "result acceptance", "trust the result", "结果验收", "结果可信度", "结果判断", "输出诊断", "结果审查", "结构身份", "质子转移", "冻结基底", "最小重算", "历史结果复用", "能量异常", "species identity", "proton transfer", "frozen substrate", "minimal recomputation", "candidate reuse", "aiida", "converged-with-error", "unfinished output", "truncated output", "parser status", "partial output", "stale directory", "wrong restart", "force-set integrity", "phonopy parser"), ("references/fundamentals.md", "references/diagnostics-and-pitfalls.md", "references/contracts.md", "references/reaction-state-audit.md", "references/evidence/aiida-parser-exit-state.md", "references/evidence/ase-vasp-directory-restart-boundary.md", "references/evidence/phonopy-vasprun-data-contract.md"), True),
    ("thermochemistry_free_energy", "free_energy", ("free energy", "free-energy", "thermochemistry", "helmholtz", "gibbs free energy", "vibrational free energy", "zero-point energy", "zero point energy", "quasi-harmonic", "quasiharmonic", "qha", "thermodynamic integration", "free energy perturbation", "热力学自由能", "自由能", "热化学", "吉布斯自由能", "亥姆霍兹", "振动自由能", "零点能", "准谐", "热力学积分"), ("references/advanced-workflows.md", "references/phonons-md-mlff.md"), True),
    ("defect_charge_correction", "defect_charge_correction", ("efnv", "e-fnv", "fnv correction", "freysoldt", "kumagai", "kumagai-oba", "finite-size correction", "finite size correction", "potential alignment", "charged defect formation energy", "缺陷电荷校正", "电荷校正", "有限尺寸修正", "势对齐", "带电缺陷形成能"), ("references/surfaces-defects.md", "references/electrostatics-and-charged-systems.md"), True),
    ("bse_optics", "bse_optics", ("excitonic wavefunction", "bse gpu", "optical absorption", "optical spectrum", "excitonic spectrum", "exciton", "bse optics", "bse dielectric", "光学吸收", "光学谱", "激子谱", "激子", "bse介电"), ("references/gw-bse-nmr-xas.md", "references/vasp-version-matrix.json", "references/evidence/vasp-known-issues-2026-wannier-response.md"), True),
    ("excited_state_defect", "excited_state_defect", ("delta-scf", "delta scf", "excited defect", "excited-state defect", "defect excitation", "激发态缺陷", "缺陷激发态", "激发缺陷"), ("references/advanced-workflows.md", "references/surfaces-defects.md"), True),
    ("occupation_matrix_control", "occupation_matrix_control", ("occupation matrix control", "occupation-matrix control", "occupation matrix", "occupancy matrix", "占据矩阵控制", "占据矩阵", "轨道占据", "局域化态"), ("references/advanced-workflows.md", "references/magnetism-u-soc.md"), True),
    ("transport", "transport", ("transport", "mobility", "scattering", "amset", "输运", "迁移率", "散射率", "电输运", "hybrid dfpt", "hybrid dielectric", "polar response"), ("references/advanced-workflows.md", "references/convergence.md", "references/evidence/transport-amset-convergence.md", "references/evidence/amset-dfpt-hybrid-response-boundary.md"), True),
    ("advanced_md_sampling", "advanced_md", ("metadynamics", "umbrella sampling", "umbrella integration", "blue moon", "blue-moon", "thermodynamic integration", "interface pinning", "biased molecular dynamics", "constrained molecular dynamics", "advanced molecular dynamics", "advanced md", "enhanced sampling", "reaction coordinate", "collective variable", "伞形采样", "偏置分子动力学", "约束分子动力学", "增强采样", "反应坐标", "集体变量", "元动力学", "蓝月系综", "热力学积分", "界面钉扎"), ("references/advanced-workflows.md", "references/phonons-md-mlff.md"), True),
    ("electron_phonon", "electron_phonon", ("electron-phonon", "electron phonon", "elph transport", "elph self-energy", "elph", "elph_selfen", "elph_transport", "elph_selfen_gaps", "elph_selfen_band_start", "elph_wf_comm_opt", "phonon self-energy", "phonon coupling", "电子声子", "电子-声子", "电子声子耦合", "电子声子自能", "声子耦合", "bandgap renormalization", "零点重整化", "输运系数"), ("references/phonons-md-mlff.md", "references/vasp-version-matrix.json", "references/evidence/vasp-known-issues-2026-electron-phonon.md"), True),
    ("wannier_crpa", "wannier_crpa", ("wannier interpolation", "wannier-interpolated", "kpoints_wan", "lscdm", "scdm", "cutoff_type", "wanproj", "wannier90_win", "wannier", "wannier90", "crpa", "constrained random phase", "localized orbitals", "局域轨道", "瓦尼尔", "约束随机相位近似"), ("references/advanced-workflows.md", "references/gw-bse-nmr-xas.md", "references/evidence/vasp-known-issues-2026-wannier-response.md"), True),
    ("dimer_transition", "dimer", ("improved dimer", "dimer method", "dimer", "vtst dimer", "idimer", "idm", "irc", "improved dimer method", "改进二聚体", "二聚体法", "反应坐标路径"), ("references/neb.md", "references/vasp-version-matrix.json"), True),
    ("dispersion_meta_gga", "dispersion_meta_gga", ("dft-d4", "dftd4", "dft-d3", "dispersion correction", "vdw correction", "meta-gga", "metagga", "meta gga", "libxc", "mbj", "lmbj", "色散修正", "范德华", "meta-gga", "元泛函"), ("references/advanced-workflows.md", "references/vasp-version-matrix.json"), True),
    ("bader_charge", "bader", ("bader", "charge partition", "bader charge", "电荷分析", "bader电荷", "原子电荷"), ("references/advanced-workflows.md", "references/surfaces-defects.md"), False),
    ("structure_geometry", "structure_geometry", ("periodic boundary", "periodic boundaries", "minimum image", "minimum-image", "mic", "interatomic distance", "atomic distance", "周期性边界", "周期性边界条件", "最小镜像", "原子距离"), ("references/input-consistency.md", "references/surfaces-defects.md"), False),
    ("neb", "neb", ("libmbd", "neb", "nudged elastic band", "过渡态", "迁移能垒", "能垒", "鞍点", "transition state"), ("references/neb.md", "references/vasp-version-matrix.json", "references/evidence/vasp-known-issues-2026-boundaries.md"), True),
    ("phonon", "phonon", ("imaginary phonon", "imaginary mode", "soft mode", "f/i=", "phonon instability", "phonon", "phonons", "frequency", "frequencies", "vibrational frequency", "vibrational frequencies", "vibrational modes", "phonopy", "声子", "频率", "振动", "振动频率", "虚频", "软模", "不稳定声子", "dfpt", "finite displacement", "frozen displacement", "force-set integrity", "broken vasprun", "force drift"), ("references/phonons-md-mlff.md", "references/evidence/imaginary-phonon-diagnosis.md", "references/evidence/phonopy-vasprun-data-contract.md"), True),
    ("response", "response", ("timedev", "timeev", "tddft", "time-dependent tddft", "time propagation", "gw", "g0w0", "gw0", "bse", "bethe salpeter", "bethe-salpeter", "pygwbse", "nmr", "xas", "optical response", "dielectric response", "lepsilon", "lcalceps", "loptics", "lpead", "born effective charge", "born charge", "piezoelectric", "介电", "光学响应", "核磁", "吸收谱", "born电荷", "压电"), ("references/gw-bse-nmr-xas.md", "references/vasp-version-matrix.json", "references/evidence/vasp-known-issues-2026-wannier-response.md", "references/evidence/dfpt-dielectric-born-piezo.md"), True),
    ("aimd", "aimd", ("aimd", "molecular dynamics", "nvt", "nve", "npt", "nph", "msd", "mean squared displacement", "diffusion", "分子动力学", "从头算分子动力学", "md", "trajectory", "equilibration", "autocorrelation", "sampling", "ensemble", "轨迹", "温度采样", "平衡", "系综", "统计采样", "均方位移", "扩散"), ("references/phonons-md-mlff.md", "references/evidence/vasp-md-ensemble-sampling.md", "references/evidence/aimd-diffusion-gates.md"), True),
    ("mlff", "mlff", ("mlff", "ml_mode", "machine learned force", "machine learning force", "machine-learned force", "machine learning potential", "machine-learned potential", "machine learned potential", "learned potential", "tensorpotential", "tensor potential", "grace", "机器学习势", "机器学习力场", "训练势"), ("references/phonons-md-mlff.md", "references/evidence/vasp-mlff-production-gates.md",), True),
    ("surface_adsorption", "surface", ("surface", "surfaces", "slab", "adsorption", "表面", "吸附", "真空层", "功函数", "偶极修正"), ("references/surfaces-defects.md",), True),
    ("defect", "defect", ("defect", "defects", "vacancy", "substitution", "interstitial", "charged defect", "charged defects", "缺陷", "空位", "替位", "间隙", "形成能", "电荷态", "带电缺陷", "shakenbreak", "shake and break", "rattle", "bond distortion", "fully ionised"), ("references/surfaces-defects.md", "references/evidence/defect-search-and-corrections.md", "references/evidence/shakenbreak-charge-state-rattle-boundary.md"), True),
    ("charged_system", "charged_system", ("charged system", "charged cell", "charged slab", "charged molecule", "charged defect", "charged defects", "coulomb truncation", "kernel truncation", "kernel_truncation", "ltruncate", "idimensionality", "isurface", "electrostatic correction", "带电体系", "带电晶胞", "带电表面", "带电 slab", "带电slab", "带电分子", "带电缺陷", "库仑截断", "静电修正", "维度截断", "nelect", "lmono", "ltrunc"), ("references/electrostatics-and-charged-systems.md", "references/surfaces-defects.md", "references/evidence/vasp-known-issues-2026-boundaries.md", "references/evidence/charged-coulomb-truncation.md"), True),
    ("spin_u_soc", "magnetism", ("dft+u", "dft u", "hubbard u", "hubbard", "ldautype", "ldauu", "ldauj", "magnetism", "magnetic order", "ferromagnetic", "antiferromagnetic", "ferrimagnetic", "spin", "soc", "spin-orbit", "占据矩阵", "自旋", "磁性", "磁序", "磁矩", "强关联", "自旋轨道", "非共线"), ("references/magnetism-u-soc.md", "references/evidence/dftu-method-and-provenance.md"), True),
    ("bonding_analysis", "bonding", ("lobster", "lobsterpy", "cohp", "icohp", "charge spilling", "投影质量", "成键分析"), ("references/advanced-workflows.md",), True),
    ("bands_dos", "bands", ("band structure", "bands", "dos", "态密度", "能带", "带隙", "费米面", "band gap", "pyprocar", "sumo", "procar", "projected bands", "orbital projection", "fermi surface", "unfolding", "hybrid band split", "IBZKPT", "zero weight k point", "split folders"), ("references/input-consistency.md", "references/evidence/pyprocar-sumo-postprocess-selection.md", "references/evidence/sumo-hybrid-band-split-provenance.md"), True),
    ("solvation_electrochem", "solvation", ("solvation", "implicit solvent", "implicit electrolyte", "electrochem", "electrochemical", "vaspsol", "vaspsol++", "constant potential", "constant-potential", "she", "rhe", "pzc", "standard hydrogen electrode", "reference electrode", "溶剂", "隐式溶剂", "电化学", "电极", "恒电势", "连续介质", "零电荷电位", "空腔参数", "cavity parameter", "pourbaix", "勒让德", "legendre", "恒电位吸附"), ("references/advanced-workflows.md", "references/electrostatics-and-charged-systems.md", "references/evidence/implicit-interface-model-validation.md"), True),
    ("polarization_field", "polarization", ("polarization", "berry phase", "finite field", "ferroelectric", "极化", "贝里相", "有限电场", "铁电"), ("references/advanced-workflows.md",), True),
    ("elastic_thermo", "elastic", ("elastic", "elastic constants", "mechanical", "thermal expansion", "弹性", "力学常数", "热膨胀", "热性质"), ("references/advanced-workflows.md",), False),
    ("constrained_state", "constrained", ("constrained occupation", "fixed occupation", "ferwe", "ferdo", "constrained dft", "constrained moment", "occupation matrix", "约束 dft", "约束磁矩", "约束占据", "占据矩阵", "电荷转移"), ("references/advanced-workflows.md", "references/vasp-version-matrix.json", "references/evidence/vasp-known-issues-2026-constrained-gw.md"), True),
    ("convergence", "convergence", ("lnoaugxc", "openacc", "openmp target", "amd gpu", "nvidia gpu", "cray compiler", "kpar", "mpi deadlock", "rot.f", "gradient not orthogonal", "convergence", "converge", "收敛", "不收敛", "振荡", "oscillation", "brmix", "edwav", "edddav", "zpotrf", "zbrent", "nelm", "encut", "k-point", "kpoints", "k 点", "截断能", "oom", "out of memory", "内存不足", "error", "报错", "vaspup2.0", "path collision", "integer expression expected", "Custodian recovery", "protocol drift", "handbook default"), ("references/convergence.md", "references/diagnostics-and-pitfalls.md", "references/vasp-version-matrix.json", "references/evidence/vasp-known-issues-2026-gpu-meta-gga.md", "references/evidence/vasp-known-issues-2026-boundaries.md", "references/evidence/vaspup-path-collision-and-observable-scope.md", "references/evidence/custodian-recovery-protocol-drift.md", "references/evidence/handbook-defaults-and-scope.md"), True),
    ("relax_static", "relax_static", ("relax", "relaxation", "relaxations", "geometry optimization", "structural optimization", "structure optimization", "atomate2", "materials project", "input-set comparison", "输入集可比性", "结构优化", "几何优化", "弛豫", "静态能", "单点能", "static"), ("references/workflow-routing.md", "references/convergence.md"), True),
)

_ERROR_TERMS = (
    "brmix", "zbrent", "nelm", "ediffg", "too many bands", "segmentation fault",
    "out of memory", "oom", "内存不足", "电子不收敛", "自洽场振荡", "报错", "error",
)


def _normalise(text: str) -> str:
    if not isinstance(text, str):
        raise TypeError("task text must be a string")
    value = text.casefold().replace("\uff0b", "+").replace("\uff0d", "-")
    return re.sub(r"\s+", " ", value).strip()


def _requested_response_mode(text: str) -> str:
    value = _normalise(text)
    teaching = ("why", "为什么", "what is", "what does", "是啥", "是什么", "什么意思", "什么叫", "看不懂", "解释一下", "讲解", "教学模式", "teach me", "explain this")
    compact = ("简短回答", "简洁回答", "只给结论", "不要展开", "不需要解释", "无需解释", "简洁模式", "compact mode", "brief answer", "just the answer", "no explanation")
    if any(_phrase_matches(term, value) for term in teaching):
        return "teaching"
    if any(_phrase_matches(term, value) for term in compact):
        return "compact"
    return "profile"


def _phrase_matches(phrase: str, text: str) -> bool:
    # Short ASCII tokens such as ``md`` must not match inside unrelated words
    # (for example ``thermodynamics``). Chinese phrases are matched by
    # substring because adjacent Chinese characters have no word boundary.
    if phrase.isascii() and re.fullmatch(r"[a-z0-9+_.-]+", phrase):
        token = phrase.casefold()
        return re.search(r"(?<![a-z0-9_])" + re.escape(token) + r"(?![a-z0-9_])", text) is not None
    return phrase.casefold() in text


def _canonical_terms(text: str, intent: str) -> list[str]:
    # Preserve discriminating names, observables and literal INCAR tags before
    # broad workflow vocabulary. FTS has a bounded term budget; appending these
    # after generic synonyms used to lose the knowledge requested by the user.
    anchors = [term for term in ("pygwbse", "atomate2", "lobster", "lobsterpy", "vaspup", "vaspup2.0", "aiida", "quacc", "pyprocar", "sumo", "procar", "shakenbreak", "rattle", "wolverton", "mironenko", "kitchin", "ishikawa", "vtst", "phonopy", "materials project", "custodian", "ase", "edwav", "edddav", "zbrent", "zpotrf", "brmix", "dentet", "ws2", "non-monotonic", "rot.f", "dimcar", "modecar", "saxis", "lvhar", "lvacpotav", "lscdm", "kpoints_wan", "wanproj", "elph_selfen", "elph_transport", "elph_wf_comm_opt", "lnoaugxc", "openacc", "openmp target", "ferwe", "ferdo", "kernel_truncation", "libmbd", "timedev", "timeev", "npar", "ncore", "lrpaforce", "nmr", "xas", "qha", "ferromagnetic", "antiferromagnetic", "ferrimagnetic", "ontop", "bridge", "fcc", "hcp", "pt111") if _phrase_matches(term, text)]
    for phrase, expansion in (
        ("功函数", "work function"), ("磁晶各向异性", "magnetocrystalline anisotropy MAE"),
        ("平衡", "equilibration"), ("能量漂移", "energy drift NVE"),
        ("速度自相关", "velocity autocorrelation"), ("投影质量", "projection charge spilling"),
        ("冻结位移", "finite displacement static forces"), ("多体积", "QHA volume free energy"),
        ("参考态", "reference energy"), ("磁态搜索", "magnetic ordering search"),
        ("光学介电", "optical dielectric NBANDS"), ("投影力", "projected force optimizer"),
    ):
        if phrase in text:
            anchors.append(expansion)
    for phrase in ("charge spilling", "velocity autocorrelation", "equilibration", "energy drift", "work function", "magnetocrystalline anisotropy", "projected force", "finite displacement", "input set", "magnetic ordering", "optical dielectric"):
        if phrase in text:
            anchors.append(phrase)
    terms = [*anchors, intent]
    if any(term in text for term in _ERROR_TERMS):
        terms.extend(("diagnostic", "error", "convergence"))
    if any(term in text for term in ("oom", "out of memory", "内存不足")):
        terms.extend(("OOM", "memory", "out-of-memory"))
    if "soc" in text or "自旋轨道" in text:
        terms.extend(("SOC", "LSORBIT", "LNONCOLLINEAR"))
    if "dft+u" in text or "hubbard" in text or "强关联" in text:
        terms.extend(("DFT+U", "LDAU", "LMAXMIX"))
    if "phonon" in text or "声子" in text or "虚频" in text:
        terms.extend(("phonon", "imaginary", "force", "supercell"))
    if "surface" in text or "slab" in text or "表面" in text or "吸附" in text:
        terms.extend(("surface", "slab", "vacuum", "IDIPOL"))
    if "defect" in text or "缺陷" in text or "空位" in text:
        terms.extend(("defect", "charge", "finite-size", "alignment"))
    if intent == "charged_system":
        terms.extend(("charged", "NELECT", "electrostatics", "finite-size", "alignment", "KERNEL_TRUNCATION", "LTRUNCATE", "IDIMENSIONALITY", "ISURFACE", "compensating background"))
    if any(term in text for term in ("kernel_truncation", "kernel truncation", "coulomb truncation", "库仑截断")):
        terms.extend(("KERNEL_TRUNCATION", "LTRUNCATE", "IDIMENSIONALITY", "Coulomb"))
    if "neb" in text or "过渡态" in text or "能垒" in text:
        terms.extend(("NEB", "endpoint", "image", "saddle"))
    if "gw" in text or "bse" in text or "xas" in text or "nmr" in text:
        terms.extend(("GW", "BSE", "response", "NBANDS"))
    if intent == "solvation":
        terms.extend(("solvation", "electrochemical", "implicit electrolyte", "VASPsol", "VASPsol++", "constant-potential", "patched", "charge", "reference"))
    if intent == "polarization":
        terms.extend(("polarization", "Berry", "finite field", "branch"))
    if intent == "elastic":
        terms.extend(("elastic constants", "strain", "stress", "tensor"))
    if intent == "bonding":
        terms.extend(("LOBSTER", "projection", "charge spilling", "band overlap", "basis", "COHP", "ICOHP"))
    if intent == "input_audit":
        terms.extend(("INCAR", "POSCAR", "KPOINTS", "POTCAR", "TITEL", "LEXCH", "PAW", "species order", "ENMAX", "ENMIN", "ZVAL", "selective dynamics", "restart provenance", "fundamentals", "input consistency"))
    if intent == "electronic_settings":
        terms.extend(("ISMEAR", "SIGMA", "EFERMI", "MIDGAP", "smearing", "metal", "semiconductor", "free energy", "entropy T*S", "energy without entropy", "energy(sigma->0)", "electronic convergence"))
    if intent == "static_energy":
        terms.extend(("static", "single point", "TOTEN", "energy without entropy", "energy(sigma->0)", "relaxation provenance", "comparable energy", "parent structure"))
    if intent == "hybrid":
        terms.extend(("hybrid functional", "HSE", "PBE0", "LHFCALC", "AEXX", "HFSCREEN", "band structure", "WAVECAR", "restart"))
    if intent == "version_diagnostics":
        terms.extend(("Known issues", "Changelog", "exact version", "exact build", "version fix", "workaround scope"))
    if intent == "output_assessment":
        terms.extend(("execution status", "numerical convergence", "physical adequacy", "OUTCAR", "OSZICAR", "blocking unknown", "acceptance"))
    if intent == "constrained":
        terms.extend(("constraint", "occupation", "moment", "charge transfer"))
        if any(term in text for term in ("ferwe", "ferdo", "constrained occupation", "fixed occupation")):
            terms.extend(("FERWE", "FERDO", "ISMEAR=-2", "LDIAG", "state order", "KnownIssue60"))
    if intent == "excited_state_defect":
        terms.extend(("Delta-SCF", "excited defect", "occupation", "spin", "charge", "state identity"))
    if intent == "occupation_matrix_control":
        terms.extend(("occupation matrix", "DFT+U", "localization", "metastable", "MAGMOM", "LDAUPRINT"))
    if intent == "transport":
        terms.extend(("transport", "mobility", "scattering", "uniform k-mesh", "LWAVE", "deformation potential", "dielectric"))
    if intent == "aimd":
        terms.extend(("MD", "POTIM", "NSW", "temperature", "trajectory"))
    if intent == "mlff":
        terms.extend(("MLFF", "ML_MODE", "training", "force field", "held-out", "extrapolation", "validation", "production"))
    if intent in {"advanced_md", "advanced_md_sampling"}:
        terms.extend(("advanced MD", "ICONST", "REPORT", "collective variable", "umbrella", "metadynamics", "blue moon", "free energy"))
    if intent == "free_energy":
        terms.extend(("free energy", "Helmholtz", "Gibbs", "vibrational free energy", "zero-point", "ZPE", "entropy", "QHA", "volume grid", "thermodynamic integration", "VCAIMAGES", "SCALEE", "TILAMBDA", "reference Hamiltonian", "lambda", "reversibility", "autocorrelation", "uncertainty"))
        if any(term in text for term in ("reaction", "adsorption", "solvation", "standard state", "反应", "吸附", "溶剂", "标准态")):
            terms.extend(("reaction", "adsorption", "standard state", "thermodynamic cycle", "solvation", "double counting"))
    if intent == "defect_charge_correction":
        terms.extend(("charged defect", "formation energy", "eFNV", "FNV", "Kumagai-Oba", "Freysoldt", "potential alignment", "finite-size", "dielectric tensor", "correction uncertainty"))
    if intent == "bse_optics":
        terms.extend(("BSE", "optical absorption", "excitonic spectrum", "dielectric", "NBANDS", "k-points", "frequency grid", "broadening", "q-point"))
        if any(term in text for term in ("optical", "光学", "dielectric", "介电")):
            terms.extend(("Dielectric properties of Si using BSE", "optical absorption", "excitonic"))
        if "gpu" in text or "openacc" in text or "excitonic wavefunction" in text:
            terms.extend(("GPU", "OpenACC", "excitonic wavefunction", "KnownIssue97"))
    if intent == "response" and any(term in text for term in ("born", "born charge", "born effective charge", "压电", "piezoelectric", "lcalceps", "lepsilon")):
        terms.extend(("LEPSILON", "LCALCEPS", "Born effective charges", "piezoelectric", "ionic contribution", "electronic contribution", "DFPT"))
    if intent == "response" and any(term in text for term in ("timedev", "timeev", "tddft", "time propagation")):
        terms.extend(("TDDFT", "ALGO=TIMEEV", "Gamma version", "complex coefficients", "KnownIssue101"))
    if intent == "electron_phonon":
        terms.extend(("electron-phonon", "ELPH", "PHON_LMC", "PHON_NSTRUCT", "ELPH_MODE", "supercell", "q-mesh", "HDF5"))
        if any(term in text for term in ("elph_selfen", "elph self-energy", "电子声子自能")):
            terms.extend(("ELPH_SELFEN", "ELPH_SELFEN_GAPS", "ELPH_SELFEN_BAND_START", "ELPH_SELFEN_BAND_STOP"))
        if "elph_transport" in text or "elph transport" in text:
            terms.extend(("ELPH_TRANSPORT", "ELPH_TRANSPORT_DRIVER", "mobility"))
        if "elph_wf_comm_opt" in text:
            terms.extend(("ELPH_WF_COMM_OPT", "ELPH_WF_REDISTRIBUTE", "MPI_TAG_UB"))
        if "band range" in text or "restrictive band" in text:
            terms.extend(("ELPH_SELFEN_BAND_START", "ELPH_SELFEN_BAND_STOP", "out-of-bounds", "KnownIssue104"))
    if intent in {"spin_u_soc", "magnetism"} and any(term in text for term in ("ldautype", "ldauu", "ldauj", "u-j", "dft+u", "占据矩阵", "磁性") ):
        terms.extend(("LDAU", "LDAUTYPE", "LDAUL", "LDAUU", "LDAUJ", "U-J", "LMAXMIX", "occupation matrix", "MAGMOM", "state search"))
    if intent == "phonon" and any(term in text for term in ("imaginary", "虚频", "soft mode", "软模", "f/i=", "不稳定声子")): 
        terms.extend(("imaginary phonon", "f/i=", "eigenvector", "q-point", "force residual", "supercell", "IFC_ASR", "mode following", "stabilization"))
    if intent == "phonon" and "phonopy" in text and any(term in text for term in ("do not relax", "not relax", "不弛豫", "静态力")):
        terms.extend(("Phonopy finite-displacement static-force", "not relax", "static forces", "finite displacement"))
    if intent == "aimd" and any(term in text for term in ("trajectory", "equilibration", "autocorrelation", "sampling", "平衡", "统计采样")):
        terms.extend(("trajectory", "equilibration", "production", "autocorrelation", "block statistics", "ensemble", "drift"))
    if intent == "wannier_crpa":
        terms.extend(("Wannier", "LOCPROJ", "LSCDM", "LWANNIER90", "VASP2WANNIER90", "CRPA", "NCRPA_BANDS", "NTARGET_STATES", "disentanglement"))
        if any(term in text for term in ("lscdm", "scdm", "kpoints_wan", "wannier interpolation", "wannier-interpolated")):
            terms.extend(("LSCDM", "CUTOFF_TYPE", "KPOINTS_WAN", "Wannier interpolation", "KnownIssue106", "KnownIssue105"))
    if intent in {"dimer", "dimer_transition"}:
        terms.extend(("improved dimer", "IBRION=44", "FINDIFF", "DIMER_DIST", "negative curvature", "IRC", "IRCCAR"))
    if intent == "dispersion_meta_gga":
        terms.extend(("DFT-D4", "IVDW=13", "DFTD4_MODEL", "DFTD4_XC", "METAGGA", "LASPH", "LIBXC", "ENCUT"))
    if intent in {"bader", "bader_charge"}:
        terms.extend(("Bader", "CHGCAR", "ACF.dat", "charge partition", "ZVAL"))
    if intent == "structure_geometry":
        terms.extend(("periodic boundary", "minimum image", "MIC", "interatomic distance", "fractional coordinates"))
    if intent == "surface_adsorption":
        terms.extend(("surface", "slab", "vacuum", "work function", "表面", "功函数"))
    if intent in {"spin_u_soc", "magnetism"}:
        terms.extend(("magnetic order", "MAGMOM", "LDAUTYPE", "LDAUU", "LDAUJ", "U-J", "LMAXMIX", "occupation matrix", "multiple magnetic starts", "local moments", "matched energy comparison"))
    if intent == "convergence":
        terms.extend(("target quantity", "observable", "resource", "one-variable test", "tolerance"))
    if "lvthw" in text or "lvaspthw" in text:
        terms.extend(("LVTHW", "LVASPTHW", "author document"))
        terms.extend(token.upper() for token in re.findall(r"\b(?:ex|a|s)\d+\b", text, flags=re.IGNORECASE))
    if any(term in text for term in ("真实案例", "论坛案例", "forum case", "real case", "reported workaround")):
        terms.extend(("VASP Forum", "Custodian", "Real case", "reported workaround"))
    if "初始结构" in text or "合理结构" in text or "initial structure" in text or "initial geometry" in text:
        terms.extend(("initial structure", "initial geometry", "合理结构"))
    if any(term in text for term in ("grace", "ml_grace_model", "tensorpotential", "tensor potential")):
        terms.extend(("GRACE", "ML_GRACE_MODEL", "tensorpotential"))
    if "born" in text and any(term in text for term in ("charge", "charged", "born charge", "born-charge")):
        terms.extend(("Born effective charge", "acoustic sum rule", "LCALCEPS", "LEPSILON"))
    if any(term in text for term in ("interpolat", "q-point", "q point", "q点", "低对称")):
        terms.extend(("phonon interpolation", "Fourier", "q-point", "low-symmetry", "supercell"))
    if any(term in text for term in ("band structure", "bands", "dos", "能带", "态密度", "带隙")):
        terms.extend(("bands", "DOS", "band gap"))
    if any(term in text for term in ("convergence", "converge", "收敛", "不收敛", "振荡", "encut", "k-point", "kpoints", "截断能")):
        terms.extend(("convergence", "ENCUT", "KPOINTS"))
    if any(term in text for term in ("relax", "relaxation", "结构优化", "几何优化", "弛豫", "静态能", "单点能")):
        terms.extend(("relaxation", "static"))
    if intent == "relax_static":
        terms.extend(("relaxation", "static", "ionic", "energy"))
        if "pbesol" in text or "pbe_54" in text or "atomate2" in text:
            terms.extend(("PBEsol", "PBE_54", "VASP input-set comparability", "Materials Project"))
    if any(term in text for term in ("lnoaugxc", "openacc", "openmp target", "amd gpu", "nvidia gpu", "cray compiler")):
        terms.extend(("GPU", "OpenACC", "OpenMP target", "LNOAUGXC", "ISPIN", "FFT grid", "stress", "force", "KnownIssue103"))
    if "libmbd" in text:
        terms.extend(("libMBD", "KPOINTS", "KSPACING", "NEB", "ScaLAPACK", "KnownIssue91", "KnownIssue74"))
    if any(term in text for term in ("npar", "ncore", "gw band parallel")) and ("gw" in text or "g0w0" in text):
        terms.extend(("GW", "NPAR", "NCORE", "band parallelization", "KnownIssue59"))
    if "lrpaforce" in text:
        terms.extend(("LRPAFORCE", "LDAU", "RPA force", "double counting", "KnownIssue67"))
    if "kernel_truncation" in text or "kernel truncation" in text or "idimensionality" in text or "isurface" in text or "库仑截断" in text:
        terms.extend(("KERNEL_TRUNCATION", "LTRUNCATE", "IDIMENSIONALITY", "ISURFACE", "compensating background", "stress", "vacuum thickness", "KnownIssue40", "KnownIssue32"))
    if "lvthw" in text or "lvaspthw" in text:
        terms.extend(("LVTHW", "LVASPTHW", "author document"))
        terms.extend(token.upper() for token in re.findall(r"\b(?:ex|a|s)\d+\b", text, flags=re.IGNORECASE))
        if "ex13" in text:
            terms.extend(("EX13", "EX13", "合理结构", "initial structure"))
    if intent == "convergence" and "relaxation order" in text:
        terms.extend(("Community convergence-testing", "relaxation-order", "re-relax"))
    # High-specificity tasks should not be diluted by the broad response or
    # convergence vocabulary that is useful for ordinary questions. Keeping
    # these compact queries also improves FTS ranking for author case records.
    if "lvthw" in text or "lvaspthw" in text:
        exact = ["LVTHW", "LVASPTHW", "author document"]
        exact.extend(token.upper() for token in re.findall(r"\b(?:ex|a|s)\d+\b", text, flags=re.IGNORECASE))
        exact.extend(("initial structure", "initial geometry", "合理结构", "electronic convergence", "diagnostic"))
        return list(dict.fromkeys(exact))
    if intent == "surface" and any(term in text for term in ("adsorption", "吸附")):
        return ["adsorption", "surface", "reference", "coverage", "adsorbate", "site", "ontop", "bridge", "fcc", "hcp"]
    if intent == "surface" and any(term in text for term in ("work function", "功函数")):
        return ["surface", "slab", "work function", "vacuum", "dipole", "IDIPOL", "表面", "功函数", "吸附"]
    if intent == "response" and "bse" in text and any(term in text for term in ("optical", "光学", "dielectric", "介电")):
        return ["BSE", "dielectric", "optical", "absorption", "excitonic", "Dielectric properties of Si using BSE", "NBANDS"]
    return list(dict.fromkeys(terms))


def _route_active_intent(text: str, *, vasp_version: str = "unknown") -> IntentRoute:
    """Route a natural-language request to one primary VASP workflow.

    Matching is intentionally conservative.  A low-confidence route tells the
    caller to ask for the observable before proposing parameters.
    """

    normalised = _normalise(text)
    if vasp_version == "unknown":
        version_match = re.search(
            r"\bvasp(?:\s*(?:version|版本))?\s*(\d+\.\d+(?:\.\d+)?)\b"
            r"|\b(?:version|版本)\s*(\d+\.\d+(?:\.\d+)?)\b",
            normalised,
        )
        if version_match:
            vasp_version = version_match.group(1) or version_match.group(2)
    candidates: list[tuple[int, tuple[str, str, tuple[str, ...], tuple[str, ...], bool], list[str]]] = []
    for item in _INTENTS:
        intent_id, workflow, phrases, refs, version_sensitive = item
        matched = [phrase for phrase in phrases if _phrase_matches(phrase, normalised)]
        if intent_id == "input_audit" and any(_phrase_matches(tag, normalised) for tag in ("potcar", "poscar", "incar", "文件配对", "数组长度")):
            matched.append("input metadata")
        if workflow == "free_energy" and any(_phrase_matches(word, normalised) for word in ("gibbs", "che", "1 bar", "1 m", "标准态")):
            matched.append("thermochemistry")
        if workflow == "free_energy" and any(_phrase_matches(word, normalised) for word in ("prefactor", "vibrational entropy", "热化学修正", "振动熵")):
            matched.append("thermochemical observable")
        if workflow == "defect_charge_correction" and any(word in normalised for word in ("charged defect", "vacancy", "带电缺陷", "空位")) and any(word in normalised for word in ("correction", "校正", "介电常数")):
            matched.append("defect correction context")
        if workflow == "defect_charge_correction" and not any(_phrase_matches(word, normalised) for word in ("defect", "vacancy", "charged", "efnv", "fnv", "freysoldt", "kumagai", "缺陷", "空位", "带电")):
            matched = []
        if matched:
            score = max(len(phrase) for phrase in matched)
            # A response switch supplements the scientific objective; it must
            # not outrank an explicitly named charged/surface/phonon system.
            if workflow == "response" and set(matched) <= {"lepsilon", "loptics", "lpead"}:
                score = 1
            candidates.append((score, item, matched))
    if not candidates:
        return IntentRoute(
            intent_id="unknown",
            workflow="unknown",
            query="",
            references=("references/workflow-routing.md",),
            version_sensitive=True,
            confidence="low",
            objective=text,
            unknowns=("scientific objective and observable",),
        )
    # A generic convergence word does not override a named scientific topic.
    # Named tools select their main task while related workflows remain visible.
    named = {"pygwbse": "response", "lobster": "bonding", "lobsterpy": "bonding", "atomate2": "relax_static", "vaspup": "convergence", "vaspup2.0": "convergence", "aiida": "output_assessment", "quacc": "input_audit", "ase": "input_audit", "phonopy": "phonon", "pyprocar": "bands", "sumo": "bands", "procar": "bands", "shakenbreak": "defect", "rattle": "defect", "edwav": "convergence", "edddav": "convergence", "zpotrf": "convergence", "lscdm": "wannier_crpa", "kpoints_wan": "wannier_crpa", "elph": "electron_phonon", "elph_selfen": "electron_phonon", "elph_transport": "electron_phonon", "elph_wf_comm_opt": "electron_phonon", "gw": "response", "lnoaugxc": "convergence", "openacc": "convergence", "ferwe": "constrained", "ferdo": "constrained", "kernel_truncation": "charged_system", "libmbd": "neb", "neb": "neb", "irc": "irc_path_validation", "irccar": "irc_path_validation", "timedev": "response", "timeev": "response", "lrpaforce": "convergence", "known issue": "version_diagnostics", "known issues": "version_diagnostics", "changelog": "version_diagnostics", "mlff metadynamics": "mlff_metadynamics_failure", "metadynamics mlff": "mlff_metadynamics_failure", "poscar": "input_audit", "potcar": "input_audit", "incar": "input_audit", "ismear": "electronic_settings", "sigma": "electronic_settings", "efermi": "electronic_settings", "midgap": "electronic_settings", "lcalceps": "response", "born effective charge": "response", "born charge": "response", "piezoelectric": "response", "idimensionality": "charged_system", "isurface": "charged_system", "ldautype": "spin_u_soc", "ldauu": "spin_u_soc", "ldauj": "spin_u_soc", "single point": "static_energy", "static calculation": "static_energy", "hse": "hybrid", "pbe0": "hybrid", "hybrid functional": "hybrid", "result assessment": "output_assessment", "结果验收": "output_assessment", "velocity autocorrelation": "phonon"}
    preferred = next((route for name, route in named.items() if _phrase_matches(name, normalised)), None)
    if any(_phrase_matches(term, normalised) for term in ("what is", "what does", "meaning of", "define", "是啥", "是什么", "什么意思", "什么叫", "术语解释", "概念解释")):
        preferred = "terminology_lookup"
    elif any(_phrase_matches(term, normalised) for term in ("why", "why do", "why does", "why should", "explain why", "为什么", "为什么要", "为什么先", "原因是什么", "背后原理")):
        preferred = "teaching_why"
    # POTCAR/TITEL/LEXCH questions are input-provenance audits even when the
    # same sentence mentions meta-GGA, hybrid, or dispersion. Keep the model
    # choice as a related workflow instead of losing the pairing audit.
    if preferred not in {"terminology_lookup", "teaching_why"} and any(_phrase_matches(term, normalised) for term in ("potcar", "titel", "lexch", "pseudopotential", "paw potential", "赝势", "赝势家族")):
        preferred = "input_audit"
    if preferred is None and any(item[1][0] == "ionic_force_history" for item in candidates):
        preferred = "ionic_force_history"
    if any(_phrase_matches(word, normalised) for word in ("xas", "nmr", "核磁", "吸收谱")):
        preferred = "response"
    # An explicit charged-cell/slab/molecule scope owns the route even when
    # the question also mentions a response observable such as Born charges.
    # This prevents the response switch from hiding the electrostatic model.
    if any(_phrase_matches(word, normalised) for word in ("charged system", "charged cell", "charged slab", "charged molecule", "带电体系", "带电晶胞", "带电表面", "带电 slab", "带电slab", "带电分子")):
        preferred = "charged_system"
    ranked = sorted(candidates, key=lambda item: (item[1][0] == preferred, not (preferred and item[1][0] == "convergence"), item[0], len(item[2])), reverse=True)
    _, (intent_id, workflow, _, refs, version_sensitive), matched = ranked[0]
    related_workflows = tuple(dict.fromkeys(item[1][1] for item in ranked[1:] if item[1][1] != workflow))
    all_references = tuple(dict.fromkeys(ref for item in ranked[:4] for ref in item[1][3]))
    terms = _canonical_terms(normalised, workflow)
    if intent_id == "terminology_lookup":
        terms = [*re.findall(r"\b[a-z][a-z0-9_+.-]*\b", normalised), "VASP glossary term definition"]
    elif intent_id == "teaching_why":
        terms = [*terms, "teaching card rationale why"]
    # Preserve high-specificity case/page anchors instead of appending broad
    # workflow reference names. These anchors are what make a complete corpus
    # useful in practice: the intended card should be in the first bounded
    # result page without an embedding service.
    if "lvthw" in normalised or "lvaspthw" in normalised:
        terms = ["LVTHW", "LVASPTHW", "author", "document"]
        terms.extend(token.upper() for token in re.findall(r"\b(?:ex|a|s)\d+\b", normalised, flags=re.IGNORECASE))
        terms.extend(("initial", "structure", "geometry", "合理结构", "electronic", "convergence", "diagnostic"))
    elif "lafeo3" in normalised and any(term in normalised for term in ("dft+u", "dft u", "potcar")):
        terms = ["LaFeO3", "DFT+U", "POTCAR", "magnetic", "occupation", "reported workaround", "VASP Forum"]
    elif any(term in normalised for term in ("真实案例", "论坛案例", "forum case", "real case", "reported workaround")):
        terms.extend(("VASP Forum", "Custodian", "Real case", "reported workaround"))
    elif intent_id == "surface_adsorption" and any(term in normalised for term in ("work function", "功函数")) and not any(term in normalised for term in ("adsorption", "吸附")):
        terms = ["surface", "slab", "work", "function", "vacuum", "dipole", "IDIPOL", "表面", "功函数", "吸附"]
    elif intent_id == "response" and "bse" in normalised and any(term in normalised for term in ("optical", "光学", "dielectric", "介电")):
        terms = ["BSE", "dielectric", "optical", "absorption", "excitonic", "Dielectric", "properties", "Si", "using", "NBANDS"]
    elif intent_id == "convergence" and any(term in normalised for term in ("edwav", "rot.f", "gradient not orthogonal")):
        terms = ["EDWAV", "rot.F", "gradient not orthogonal", "Known Issues", "version diagnostics", "convergence"]
        terms.extend(token.upper() for token in ("edddav", "zbrent", "zpotrf", "brmix", "dentet") if token in normalised)
        if "custodian" in normalised:
            terms.append("custodian")
    elif intent_id == "convergence" and any(term in normalised for term in ("oom", "out of memory", "内存不足")):
        terms.extend(("OOM", "supercell", "resource", "memory", "late-stage"))
    else:
        for reference in all_references[:4]:
            stem = reference.rsplit("/", 1)[-1].rsplit(".", 1)[0]
            terms.extend(part for part in re.split(r"[-_]", stem) if part)
    if vasp_version and vasp_version != "unknown":
        terms.append(vasp_version)
    confidence = "high" if len(matched) >= 2 or len(max(matched, key=len)) >= 5 else "medium"
    bundles = []
    for _, (_, candidate_workflow, _, candidate_refs, _), phrases in ranked:
        if candidate_workflow in {b["workflow"] for b in bundles}:
            previous = next(b for b in bundles if b["workflow"] == candidate_workflow)
            previous["references"] = tuple(dict.fromkeys((*previous["references"], *candidate_refs)))
            continue
        # Each objective retains its own query and evidence requirements.
        query_terms = _canonical_terms(normalised, candidate_workflow)
        issue_match = re.search(r"known\s*issue\s*(112|113|114)|knownissue(112|113|114)", normalised)
        if issue_match:
            issue_id = next(value for value in issue_match.groups() if value)
            query_terms.extend((f"KnownIssue{issue_id}", f"issue {issue_id}"))
            candidate_refs = tuple(dict.fromkeys((*candidate_refs, "references/evidence/vasp-known-issues-112-114.md")))
        if candidate_workflow in {"convergence", "relax_static"} and any(item[1][0] == "ionic_force_history" for item in ranked):
            query_terms = ["Structure optimization", "conjugate gradient", "trialstep", "POTIM", "forces"]
        if candidate_workflow == "convergence" and any(term in normalised for term in ("edwav", "rot.f", "gradient not orthogonal")):
            candidate_refs = tuple(dict.fromkeys((
                "references/evidence/vasp-6-5-1-edwav-case.md",
                "references/evidence/vasp-known-issues-2026-boundaries.md",
                *candidate_refs,
            )))
        if any(word in normalised for word in ("magnetic restart", "磁性续算", "磁性重启", "istart", "md chgcar", "md后能带", "抽帧能带", "lmaxmix")):
            query_terms = ["restart state provenance", "MAGMOM", "ISTART", "LMAXMIX", "extrapolated", *query_terms]
        if any(word in normalised for word in ("差分电荷密度", "电荷密度差分", "charge density difference", "density subtraction", "chgcar subtraction", "恒电位", "恒电荷", "constant potential", "constant charge", "cp-vasp")):
            query_terms = ["density difference reference integrity", "electrode ensemble", "constant potential", "CHGCAR", *query_terms]
        if candidate_workflow == "free_energy" and any(w in normalised for w in ("adsorption", "gibbs", "che", "标准态", "吸附")):
            query_terms = ["Gibbs", "thermochemistry", "standard state", "hindered", "coverage", "CHE", *query_terms]
        elif candidate_workflow == "aimd" and any(w in normalised for w in ("diffusion", "msd", "扩散")):
            query_terms = ["AIMD", "diffusion", "MSD", "unwrapped", "uncertainty", *query_terms]
        elif candidate_workflow == "response" and "xas" in normalised:
            query_terms = ["XAS", "core hole", "multiplet", "L-edge", "BSE"]
        elif candidate_workflow == "response" and any(w in normalised for w in ("nmr", "核磁")):
            query_terms = ["NMR", "chemical shielding", "susceptibility", "reference", "calibration"]
        elif candidate_workflow == "bands" and len(ranked) > 1:
            query_terms = ["band structure", "DOS", "k mesh", "density of states", "Fermi"]
            if any(w in normalised for w in ("hse", "hybrid", "pbe0")):
                query_terms += ["hybrid", "HSE", "KPOINTS_OPT"]
        elif candidate_workflow == "phonon" and any(w in normalised for w in ("lo-to", "nac", "born", "极性")):
            query_terms = ["LO-TO", "NAC", "Born", "dielectric", "phonon"]
        elif candidate_workflow == "input_audit":
            query_terms = ["POTCAR", "POSCAR", "species", "LDAUU", "MAGMOM", "input consistency"]
            if any(term in normalised for term in ("titel", "lexch", "pseudopotential", "paw potential", "potcar functional", "赝势")):
                query_terms = ["POTCAR", "TITEL", "LEXCH", "PAW", "ENMAX", "ZVAL", "functional provenance", "meta-GGA"]
                candidate_refs = tuple(dict.fromkeys(("references/evidence/paw-functional-provenance.md", *candidate_refs)))
            if any(term in normalised for term in ("quacc", "ase", "custodian", "preset precedence", "co-pilot", "effective incar", "automatic mutation", "restart directory", "stale output")):
                query_terms = ["quacc", "effective VASP input", "preset", "co-pilot", "automatic mutation", "Custodian", "protocol drift", "ASE", "directory", "restart", "stale output", "provenance", *query_terms]
        elif candidate_workflow == "elastic" and any(term in normalised for term in ("elastic", "elastic constants", "应变", "弹性")):
            query_terms = ["advanced-workflows", "elastic constants", "strain", "stress", "Pulay", "elastic", *query_terms]
        elif candidate_workflow == "convergence":
            query_terms = [word for word in _ERROR_TERMS if _phrase_matches(word, normalised)] + query_terms
        if any(word in normalised for word in ("auto_ismear", "auto_ispin", "vasp_incar_updates", "参数被覆盖", "自动修复参数", "生成器覆盖", "custodian handler", "input generator override")):
            query_terms = ["generated input precedence", "automatic recovery provenance", "VASP_INCAR_UPDATES", "auto_ismear", *query_terms]
        if candidate_workflow in {"free_energy", "surface_adsorption", "output_assessment"}:
            candidate_refs = tuple(dict.fromkeys((*candidate_refs, "references/reaction-state-audit.md")))
        bundles.append({"workflow": candidate_workflow, "query": " ".join(query_terms), "references": candidate_refs, "matched_phrases": phrases, "acceptance": "method-specific evidence and provenance required; retrieval is not scientific acceptance"})
    # Independent observables sharing a workflow still need separate evidence pools.
    for observable, triggers, query in (
        ("nmr", ("nmr", "核磁"), "NMR chemical shielding susceptibility reference calibration"),
        ("work_function", ("work function", "功函数"), "work function slab vacuum dipole reference"),
    ):
        if any(_phrase_matches(word, normalised) for word in triggers):
            bundles.insert(0, {"workflow": observable, "query": query, "references": refs, "acceptance": "observable-specific evidence required"})
    minimum_evidence = {
        "free_energy": ("references/evidence/adsorption-thermochemistry-gates.md", ("target thermodynamic potential", "species standard states", "mode/statistical model", "correction and energy provenance")),
        "aimd": ("references/evidence/aimd-diffusion-gates.md", ("equilibrated trajectory and timestep", "unwrapping and drift convention", "fit/sampling interval", "uncertainty and size sensitivity")),
        "phonon": ("references/evidence/polar-phonon-nac-gates.md", ("force constants and convergence", "mode eigenvectors and q points", "Born and electronic dielectric tensors when NAC is used")),
        "response": ("references/evidence/xas-core-hole-bse.md", ("observable and response method", "core/SOC/multiplet scope when applicable", "basis and spectral convergence")),
        "nmr": ("references/evidence/nmr-post-scf.md", ("reference/calibration convention", "tensor and susceptibility treatment", "response convergence")),
        "defect_charge_correction": ("references/evidence/defect-efnv-correction-scope.md", ("state charges and relaxed/frozen geometries", "screening model", "correction method/version and size tests")),
    }
    specialized_requirements = {
        "references/evidence/ionic-force-history-diagnosis.md": ("complete step-linked active force and energy history", "maximum-force atom role and SCF evidence", "bond and optimizer-stage history before changes"),
        "references/evidence/role-mapping-and-displacement-evidence.md": ("nonempty reviewed per-geometry atom-role mapping", "explicit expected versus observed displacement-force ledger", "selected-state and whole-path comparison reviews"),
        "references/evidence/committor-dividing-surface-validation.md": ("dynamical model basins and surface configurations", "velocity protocol and unbiased shooting provenance", "per-configuration A/B/unresolved counts and uncertainty"),
        "references/evidence/infrequent-metadynamics-rate-validation.md": ("complete first-passage and censoring ledger", "transition-region bias and cumulative rescaling reference", "survival estimator calibration and deposition sensitivity"),
        "references/evidence/hamiltonian-ti-reference-and-endpoints.md": ("coupled Hamiltonian derivative and ensemble", "reference free-energy and coordinate-transformation ledger", "lambda endpoint quadrature and equilibrated-block evidence"),
        "references/evidence/blue-moon-estimator-and-barrier.md": ("coordinate and joint-constraint definition", "paired REPORT numerator/denominator production series", "equilibration blocks and integration uncertainty", "reactant normalization for rate claims"),
        "references/evidence/umbrella-overlap-and-cv-validation.md": ("window bias functions units and overlap connectivity", "orthogonal-state mixing and basin measure", "correlated-block and repeated-initialization uncertainty"),
        "references/evidence/metadynamics-bias-and-reweighting.md": ("native versus external bias implementation and version", "continuous bias and aligned trajectory ledger", "reweighting estimator normalization and effective weights"),
        "references/evidence/irc-path-validation.md": ("verified saddle and unstable mode provenance", "both signed IRC branches with step-linked structures and energies", "path continuity and chemically checked endpoint stability"),
        "references/evidence/mlff-metadynamics-failure-boundaries.md": ("time-aligned SFF/errors, structures, and bias history", "reference-validated retraining candidates", "model-specific stop point and exclusion of invalid post-failure samples"),
        "references/evidence/partial-hessian-and-displacement-restart.md": ("active Cartesian subspace and atom mapping", "displacement/force completion ledger", "exact-build checkpoint support"),
        "references/evidence/kinetic-claims-and-barrier-references.md": ("reaction network and thermodynamic conditions", "consistent endpoint and transition-state references", "kinetic versus thermodynamic claim and sensitivity"),
        "references/evidence/coverage-and-adsorption-energy-definitions.md": ("coverage denominator and site occupation", "average versus incremental energy definition", "coadsorbate configurations and interaction uncertainty"),
        "references/evidence/chemical-potential-phase-stability.md": ("elemental reference and formula-unit convention", "candidate competing phases and feasible reservoir constraints", "host metastability and omitted-phase assumptions"),
        "references/evidence/molecular-reference-and-correction-ledger.md": ("per-species correction inclusion ledger", "common reference basis and balanced cycles", "frequency source units and multiplicities"),
    }
    for bundle in bundles:
        bundle["objective"] = text
        bundle["prerequisites"] = ["validated input/model provenance"]
        if bundle["workflow"] in minimum_evidence:
            reference, requirements = minimum_evidence[bundle["workflow"]]
            bundle["references"] = tuple(dict.fromkeys((*bundle["references"], reference)))
            bundle["required_evidence"] = requirements
        else:
            bundle["required_evidence"] = ("observable-specific convergence", "input and returned-result provenance")
        bundle["required_evidence"] = tuple(dict.fromkeys((
            *bundle["required_evidence"],
            *(item for ref in bundle["references"] for item in specialized_requirements.get(ref, ())),
        )))
    dimensionality = "slab/2D" if any(w in normalised for w in ("slab", "2d", "薄膜", "二维")) else ("bulk/3D" if any(w in normalised for w in ("bulk", "3d", "体相")) else "unknown")
    return IntentRoute(
        intent_id=intent_id,
        workflow=workflow,
        query=" ".join(terms),
        matched_phrases=tuple(matched),
        references=tuple(dict.fromkeys((*all_references, *(ref for bundle in bundles for ref in bundle["references"])))) or refs,
        related_workflows=related_workflows,
        version_sensitive=version_sensitive,
        confidence=confidence,
        evidence_bundles=tuple(bundles),
        objective=text,
        system_dimensionality=dimensionality,
        unknowns=(("VASP exact version/build",) if vasp_version == "unknown" and version_sensitive else ()) + (("more than eight routes: retrieve remaining objectives explicitly",) if len(bundles) > 8 else ()),
    )


def route_intent(text: str, *, vasp_version: str = "unknown") -> IntentRoute:
    from .semantics import analyze_task
    semantics = analyze_task(text)
    route = _route_active_intent(semantics["routing_text"], vasp_version=vasp_version)
    unknowns = tuple(dict.fromkeys((*route.unknowns, *(item["code"] for item in semantics["ambiguities"]))))
    prohibited = set(semantics["excluded_targets"]) | set(semantics["deferred_targets"])
    prohibited -= set(semantics["existing_evidence_targets"])
    bundles = tuple({**bundle, "objective": text} for bundle in route.evidence_bundles if bundle["workflow"] not in prohibited)
    if route.workflow in prohibited or (route.intent_id != "unknown" and not bundles):
        candidate = next((item for item in _INTENTS if bundles and item[1] == bundles[0]["workflow"]), None)
        route = replace(route, intent_id=candidate[0] if candidate else "unknown", workflow=candidate[1] if candidate else "unknown",
                        query=bundles[0]["query"] if bundles else "", matched_phrases=(), confidence="low")
    return replace(route, objective=text, evidence_bundles=bundles, task_semantics=semantics, unknowns=unknowns,
                   related_workflows=tuple(b["workflow"] for b in bundles if b["workflow"] != route.workflow),
                   response_mode=_requested_response_mode(text),
                   confidence="low" if semantics["ambiguities"] else route.confidence)


def route_many(texts: Iterable[str], *, vasp_version: str = "unknown") -> list[IntentRoute]:
    return [route_intent(text, vasp_version=vasp_version) for text in texts]
