# Generated Chem Compute MCP Runbook Contract References

Generated from current repository `tools/mcp/chem_mcp_server.py`.
Do not hand-edit this file; rerun `generate_runbook_contract_refs.py` after MCP catalog changes.

The references are discovery/schema evidence only. They do not authorize execution, prove durable authority, or establish scientific success.

## `vasp`

Call through `chem_compute_call_tool` with this server name. Direct server invocation is diagnostic only.

| Tool | Required input fields | Read-only hint |
|---|---|---|
| `classify_vasp_campaign` | none | `unspecified` |
| `classify_vasp_campaign_dag` | none | `unspecified` |
| `diagnose_vasp_stage_failure` | `workdir` | `unspecified` |
| `generate_potcar_default` | `workdir` | `unspecified` |
| `issue_vasp_neb_continuation_submission` | `submission_locator`, `preparation_ref` | `false` |
| `monitor_vasp_campaign_readonly` | none | `unspecified` |
| `preflight_vasp_submission_strategy` | `workdir` | `unspecified` |
| `prepare_vasp_neb_continuation_submission` | `submission_locator`, `approval_ref`, `authorization_ticket_path` | `false` |
| `prepare_vasp_restart` | `workdir` | `unspecified` |
| `remote_submit_canonical_vasp_task` | `request_id`, `submission_locator`, `submission_ref` | `unspecified` |
| `stage_vasp_neb_continuation` | `source_root`, `staging_root`, `task_id`, `neb_images`, `submit_script_name` | `false` |
| `submit_canonical_vasp_task` | `request_id`, `submission_locator`, `submission_ref` | `unspecified` |
| `vasp_acceptance_by_family` | `workdir`, `task_family` | `unspecified` |
| `vasp_acceptance_check` | `workdir` | `unspecified` |
| `vasp_aimd_check` | `workdir` | `unspecified` |
| `vasp_canonical_directory_check` | `workdir` | `unspecified` |
| `vasp_charge_post_check` | `workdir` | `unspecified` |
| `vasp_compute_task_audit` | `workdir` | `unspecified` |
| `vasp_cost_queue_strategy` | `workdir` | `unspecified` |
| `vasp_defect_check` | `workdir` | `unspecified` |
| `vasp_diagnose_convergence` | none | `unspecified` |
| `vasp_dos_band_check` | `workdir` | `unspecified` |
| `vasp_elastic_eos_check` | `workdir` | `unspecified` |
| `vasp_hybrid_check` | `workdir` | `unspecified` |
| `vasp_input_bundle_compile` | `workdir`, `task_family` | `unspecified` |
| `vasp_kpoints_plan` | `strategy` | `unspecified` |
| `vasp_neb_check` | none | `unspecified` |
| `vasp_neb_input_consistency_gate` | `initial_poscar`, `final_poscar` | `unspecified` |
| `vasp_neb_qualify_barrier` | `request` | `unspecified` |
| `vasp_neb_qualify_project` | `project_root`, `task_ref` | `unspecified` |
| `vasp_parameter_reason_coverage` | `incar`, `task_family` | `unspecified` |
| `vasp_parse_aimd` | `workdir` | `unspecified` |
| `vasp_parse_dos_band` | `workdir` | `unspecified` |
| `vasp_parse_elastic_eos` | `workdir` | `unspecified` |
| `vasp_parse_neb` | none | `unspecified` |
| `vasp_parse_oszicar` | `path` | `unspecified` |
| `vasp_parse_outcar_summary` | `path` | `unspecified` |
| `vasp_parse_phonon` | `workdir` | `unspecified` |
| `vasp_parse_vasprun` | `path` | `unspecified` |
| `vasp_phonon_check` | `workdir` | `unspecified` |
| `vasp_postprocess_route` | `workdir`, `task_family` | `unspecified` |
| `vasp_potcar_verify_order` | `poscar_path`, `potcar_path` | `unspecified` |
| `vasp_profile` | none | `unspecified` |
| `vasp_recommend_task_settings` | `workdir` | `unspecified` |
| `vasp_recovery_advice` | `workdir` | `unspecified` |
| `vasp_remote_version_smoke` | none | `unspecified` |
| `vasp_restart_check` | `workdir` | `unspecified` |
| `vasp_restart_plan` | `workdir` | `unspecified` |
| `vasp_rule_catalog` | none | `unspecified` |
| `vasp_soc_magnetism_check` | `workdir` | `unspecified` |
| `vasp_task_dependency_dag_check` | `workdir` | `unspecified` |
| `vasp_task_family_check` | `workdir`, `task_family` | `unspecified` |
| `vasp_task_family_matrix` | none | `unspecified` |
| `vasp_task_readiness_audit` | `workdir` | `unspecified` |
| `vasp_validate_incar_profile` | `profile` | `unspecified` |
| `vasp_validate_input_set` | `workdir` | `unspecified` |

Tool count: `56`

## `gaussian`

Call through `chem_compute_call_tool` with this server name. Direct server invocation is diagnostic only.

| Tool | Required input fields | Read-only hint |
|---|---|---|
| `gaussian_audit_basis_ecp` | none | `unspecified` |
| `gaussian_audit_charge_multiplicity` | none | `unspecified` |
| `gaussian_audit_counterpoise` | none | `unspecified` |
| `gaussian_audit_input` | none | `unspecified` |
| `gaussian_audit_link1` | none | `unspecified` |
| `gaussian_audit_modredundant` | none | `unspecified` |
| `gaussian_audit_oniom` | none | `unspecified` |
| `gaussian_audit_qst_atom_order` | none | `unspecified` |
| `gaussian_audit_resource_policy` | none | `unspecified` |
| `gaussian_audit_route` | none | `unspecified` |
| `gaussian_build_postprocess_node` | `request` | `unspecified` |
| `gaussian_check_chk` | `chk_path` | `unspecified` |
| `gaussian_classify_error` | none | `unspecified` |
| `gaussian_cube_density` | `fchk_path`, `cube_path` | `unspecified` |
| `gaussian_cube_esp` | `fchk_path`, `cube_path` | `unspecified` |
| `gaussian_cube_mo` | `fchk_path`, `cube_path` | `unspecified` |
| `gaussian_cube_spin_density` | `fchk_path`, `cube_path` | `unspecified` |
| `gaussian_diagnose_failure` | none | `unspecified` |
| `gaussian_extract_geometry_from_chk` | `chk_path` | `unspecified` |
| `gaussian_formchk` | `chk_path`, `fchk_path` | `unspecified` |
| `gaussian_freq_from_chk` | `output_path` | `unspecified` |
| `gaussian_gate_counterpoise` | none | `unspecified` |
| `gaussian_gate_irc` | none | `unspecified` |
| `gaussian_gate_minimum` | none | `unspecified` |
| `gaussian_gate_nmr` | none | `unspecified` |
| `gaussian_gate_oniom` | none | `unspecified` |
| `gaussian_gate_open_shell` | none | `unspecified` |
| `gaussian_gate_qst` | none | `unspecified` |
| `gaussian_gate_scan` | none | `unspecified` |
| `gaussian_gate_single_point` | none | `unspecified` |
| `gaussian_gate_tddft` | none | `unspecified` |
| `gaussian_gate_thermochemistry` | none | `unspecified` |
| `gaussian_gate_transition_state` | none | `unspecified` |
| `gaussian_index_workfiles` | `work_root` | `unspecified` |
| `gaussian_parameter_reason_coverage` | `route`, `charge`, `multiplicity` | `unspecified` |
| `gaussian_parse_counterpoise` | none | `unspecified` |
| `gaussian_parse_failure` | none | `unspecified` |
| `gaussian_parse_fchk_with_cclib` | none | `unspecified` |
| `gaussian_parse_freq` | none | `unspecified` |
| `gaussian_parse_irc` | none | `unspecified` |
| `gaussian_parse_link1_sections` | none | `unspecified` |
| `gaussian_parse_log_summary` | none | `unspecified` |
| `gaussian_parse_nbo` | none | `unspecified` |
| `gaussian_parse_nmr` | none | `unspecified` |
| `gaussian_parse_oniom` | none | `unspecified` |
| `gaussian_parse_opt` | none | `unspecified` |
| `gaussian_parse_opt_freq` | none | `unspecified` |
| `gaussian_parse_population` | none | `unspecified` |
| `gaussian_parse_qst` | none | `unspecified` |
| `gaussian_parse_scan` | none | `unspecified` |
| `gaussian_parse_sp` | none | `unspecified` |
| `gaussian_parse_tddft` | none | `unspecified` |
| `gaussian_parse_ts` | none | `unspecified` |
| `gaussian_parse_with_cclib` | none | `unspecified` |
| `gaussian_pop_from_chk` | `output_path` | `unspecified` |
| `gaussian_prepare_and_submit_missing_tasks` | none | `unspecified` |
| `gaussian_profile` | none | `unspecified` |
| `gaussian_rank_recovery_options` | none | `unspecified` |
| `gaussian_recovery_plan` | none | `unspecified` |
| `gaussian_remote_slurm_smoke` | `node` | `unspecified` |
| `gaussian_remote_version_smoke` | none | `unspecified` |
| `gaussian_render_counterpoise` | `output_path` | `unspecified` |
| `gaussian_render_epr` | `output_path` | `unspecified` |
| `gaussian_render_freq` | `output_path` | `unspecified` |
| `gaussian_render_genecp` | `output_path` | `unspecified` |
| `gaussian_render_gjf` | `output_path` | `unspecified` |
| `gaussian_render_input` | `output_path` | `unspecified` |
| `gaussian_render_irc` | `output_path` | `unspecified` |
| `gaussian_render_link1` | `output_path` | `unspecified` |
| `gaussian_render_nbo` | `output_path` | `unspecified` |
| `gaussian_render_nmr` | `output_path` | `unspecified` |
| `gaussian_render_oniom` | `output_path` | `unspecified` |
| `gaussian_render_opt` | `output_path` | `unspecified` |
| `gaussian_render_opt_freq` | `output_path` | `unspecified` |
| `gaussian_render_qst2` | `output_path` | `unspecified` |
| `gaussian_render_qst3` | `output_path` | `unspecified` |
| `gaussian_render_recovery_input` | `output_path` | `unspecified` |
| `gaussian_render_scan_modredundant` | `output_path` | `unspecified` |
| `gaussian_render_sp` | `output_path` | `unspecified` |
| `gaussian_render_stability` | `output_path` | `unspecified` |
| `gaussian_render_td_dft` | `output_path` | `unspecified` |
| `gaussian_render_ts` | `output_path` | `unspecified` |
| `gaussian_restart_from_chk` | `output_path` | `unspecified` |
| `gaussian_rewrite_link0_resources` | `input_path`, `output_path` | `unspecified` |
| `gaussian_route_check` | `route` | `unspecified` |
| `gaussian_submit_ready_batch` | `manifest_path` | `unspecified` |
| `gaussian_submit_ready_task` | `manifest_path` | `unspecified` |
| `gaussian_unfchk` | `fchk_path`, `chk_path` | `unspecified` |
| `remote_gaussian_progress` | `job_ids` | `unspecified` |
| `remote_rehome_own_pending_gaussian_job` | `job_id`, `target_node`, `target_partition` | `unspecified` |
| `remote_submit_gaussian_batch_from_manifest` | `manifest_path` | `unspecified` |
| `remote_validate_compute_authorization` | none | `unspecified` |

Tool count: `92`
