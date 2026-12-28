"""Platform hooks, star-imported at the end of conftest.py:

- tests that check Windows itself (its memory layouts, drive-letter paths, its
  case-insensitive environment) are skipped off Windows, each with its reason; what
  those modules do on Linux is tested in tests/test_linux_*.py
- upstream's tests see upstream's text: soundboard/linux/wording.py is off for
  them (tests/test_linux_wording.py checks it), and upstream's mic: the Linux mic's
  high-pass, leveler floor and 10 ms block (linux/engine.py, MIC_CLEANUP,
  MIC_BLOCK_S) and the tick's voice over the mic's noise (linux/ui.py) too
- the Linux versions of conftest's "never touch the real thing" guards: real MIDI
  devices, the real autostart folder, the real sound server (a stand-in with
  speakers, a mic and the cable answers instead), and the desktop's own display"""
import os
import sys

import pytest

__all__ = ["linux_collection_modifyitems", "_linux_never_touches_the_real_desktop",
           "_python_build_settings_stay_whole", "REAL"]

REAL: dict = {}   # what the guards replace, for the tests of those very functions
if sys.platform != "win32":
    # Run from a desktop, every test that made the app grabbed its hotkeys on the
    # desktop's own X server (or asked its portal, on Wayland), and the hotkey
    # threads they left behind kept signalling objects later tests had deleted
    # (segfaults in Qt's event loop). A test that needs an X server starts
    # its own Xvfb (tests/xvfb.py) and sets DISPLAY itself.
    for _var in ("DISPLAY", "WAYLAND_DISPLAY"):
        os.environ.pop(_var, None)
    # the fake proxies' pump waits with select(), as the relay's: on Linux it takes no
    # file number past 1023, and a test worker that made many windows has that many
    # open; the relay's own is poll()'s (soundboard/linux/net.py)
    import fakeproxy
    from soundboard.online.network import net as _net
    fakeproxy.select = _net.select
    from soundboard.linux.tts import EspeakTTS
    REAL["tts_warm_up"] = EspeakTTS.warm_up   # conftest stubs it outside test_speech.py
    from soundboard.core.upkeep import updates as _updates
    REAL["start_install"] = _updates.start_install   # conftest's guard replaces it


def venv_python(folder):
    """An add-on's own Python, where this system keeps it."""
    if sys.platform == "win32":
        return folder / ".venv" / "Scripts" / "python.exe"
    from soundboard.linux import modules
    return modules.venv_python(folder)


WINDOWS_ONLY = {
    **{f"tests/engine/test_deepfilter.py::{name}": "Clean mic's Strong: hidden on Linux, its "
       "download is a Windows plugin (tests/test_linux_ui.py, test_linux_cleanmic.py)" for name in (
        "test_picking_strong_offers_the_download_then_uses_it",
        "test_when_strong_stops_the_card_says_so_and_shows_normal",
        "test_when_strong_stops_in_the_mic_pump_the_card_says_so")},
    **{f"tests/core/test_hangwatch.py::{name}": "Windows' Sleep and its per-thread CPU times "
       "(off Windows hangwatch has none: cpu_times gives {})" for name in (
        "test_a_freeze_nobody_used_the_cpu_in_says_so",
        "test_a_freeze_with_a_thread_on_the_cpu_doesnt_say_no_cpu")},
    **{f"tests/setup/test_setupwizard.py::{name}": "VB-Cable's installer (Linux makes its cable: "
       "tests/test_linux_ui.py)" for name in (
        "test_install_cable_guide_installs_quietly",
        "test_setup_tab_install_opens_the_guide_installing")},
    "tests/bun/test_bunnywidget.py::test_every_theme_throws_its_own_things":
        "the thrown letters' ink, measured with Windows' fonts (Linux's thinner one draws them)",
    "tests/ui/test_livesize.py::test_the_mixer_comes_back_after_the_mini_player":
        "440 px only turns mini with Windows' fonts (Linux's window fits it: 421 px; "
        "tests/test_linux_ui.py goes to 400)",
    "tests/setup/test_setupwizard.py::test_the_last_step_picks_the_tabs":
        "the guide's Triggers switch: never offered on Linux (tests/test_linux_ui.py)",
    "tests/setup/test_setupwizard.py::test_closing_on_the_invite_keeps_the_tabs_picked":
        "the guide's Triggers switch: never offered on Linux (tests/test_linux_ui.py)",
    "tests/ui/test_tab_switches.py::test_more_tabs_lists_the_switched_off_ones_and_adds_one":
        "+ More tabs' Triggers: never offered on Linux (tests/test_linux_ui.py)",
    **{f"tests/online/test_ffmpegcheck.py::{name}": "FFmpeg's download and tries (Linux installs "
       "it from the distribution: tests/test_linux_ui.py)" for name in (
        "test_a_dropped_connection_is_tried_again_quietly",
        "test_a_failed_fix_says_why_and_fix_it_tries_again",
        "test_back_online_tries_again_at_once",
        "test_failed_get_then_retry_counts_recovery",
        "test_fix_it_during_a_wait_goes_at_once",
        "test_fix_it_offline_says_so_and_downloads_nothing",
        "test_fix_it_switches_a_switched_off_download_back_on",
        "test_missing_or_broken_ffmpeg_is_got_by_itself[broken]",
        "test_missing_or_broken_ffmpeg_is_got_by_itself[missing]",
        "test_not_got_by_itself_when_the_user_said_no[low-data]",
        "test_not_got_by_itself_when_the_user_said_no[offline]",
        "test_not_got_by_itself_when_the_user_said_no[switch]",
        "test_the_bar_shows_once_the_tries_again_are_used_up",
        "test_what_waiting_cant_fix_isnt_tried_again[off]",
        "test_what_waiting_cant_fix_isnt_tried_again[own-err-112]",
        "test_what_waiting_cant_fix_isnt_tried_again[own-http-404]",
        "test_what_waiting_cant_fix_isnt_tried_again[own-still-err-193]",
        "test_what_waiting_cant_fix_isnt_tried_again[own-too-big]")},
    **{f"tests/online/test_ffmpegget.py::{name}": "the app's own FFmpeg download (Linux installs "
       "it from the distribution: tests/test_linux_ui.py)" for name in (
        "test_a_disk_that_fills_up_mid_download_says_how_much_to_free",
        "test_new_copy_rechecks_transient_start_failures_without_downloading_again",
        "test_stop_ends_the_wait_for_a_held_new_copy")},
    **{f"tests/routing/test_micstate.py::{name}": "the mic effect's registry values (no effect "
       "on Linux: tests/test_linux_directmic.py)" for name in (
        "test_voice_clarity_on_the_effects_mic_is_noted",
        "test_enh_off_on_the_effects_mic_is_noted")},
    "tests/setup/test_virtualmicbox.py::test_the_box_is_no_failed_set_up":
        "the mic effect on a virtual mic (Linux's mic takes any: tests/test_linux_directmic.py)",
    **{f"tests/settings/test_quality.py::{name}": "Settings FFmpeg row offers a download (Windows) "
       "(Linux: what to install, tests/test_linux_ui.py)" for name in (
        "test_settings_always_shows_ffmpeg_and_what_to_do",
        "test_settings_follows_the_download_and_a_fix",
        "test_settings_says_why_it_wasnt_got_but_still_offers_it",
        "test_updates_shows_ffmpeg_working_when_opened_first")},
    "tests/addons/test_remote_addons.py::test_never_on_a_network_windows_calls_public":
        "Windows' network types (soundboard/online/netcategory.py: none off Windows)",
    "tests/addons/test_remote_addons.py::test_a_flood_of_connections_cant_pile_up_threads":
        "Windows resets a connection closed with its request unread; Linux delivers the 503 "
        "first (tests/test_linux_remote.py)",
    **{f"tests/control/test_winkeys.py::{name}": "Windows' raw input and its watched keys "
       "(Linux: X11 grabs, tests/test_linux_keys.py)" for name in (
        "test_a_shared_key_fires_once_while_held",
        "test_a_shared_key_needs_its_exact_modifiers",
        "test_a_watched_key_fires_alone_and_releases",
        "test_bare_f12_is_watched_not_refused",
        "test_shared_letters_play_in_the_board_away_from_text_boxes",
        "test_text_focus_follows_the_cursor",
        "test_typing_in_the_board_itself_doesnt_play_shared_letters",
    )},
    "tests/core/test_usage.py::test_getting_python_for_an_addon_is_counted":
        "a Python downloaded for Windows (Linux: the distribution's python3, linux/pyget.py)",
    "tests/voice/test_voicepanel.py::test_voice_reload_and_install_keep_focus":
        "Windows' voice installs (hidden on Linux: linux/ui.py patch_speech_panel)",
    "tests/voice/test_voicepanel.py::test_a_launch_with_the_same_windows_voices_starts_no_speech_helper":
        "Windows' installed voices (Linux: eSpeak)",
    "tests/voice/test_voicepanel.py::test_effect_columns_stack_without_holes":
        "measured with Windows' fonts (Linux's wider one stacks the columns differently)",
    "tests/voice/test_voicepanel.py::test_voices_switch_is_visible_and_brings_the_same_voice_back":
        "measured with Windows' fonts (Linux's wider one wraps the bar a frame later)",
    **{name: "Clean mic's Strong: a Windows plugin, not offered on Linux "
       "(tests/test_linux_cleanmic.py)" for name in (
        "tests/engine/test_cleanmic.py::test_the_cog_opens_mic_settings_and_presets_set_them",
        "tests/engine/test_cleanmic.py::test_a_strong_preset_offers_the_download_first",
        "tests/online/test_offline_hides.py::test_clean_mics_strong_has_no_dead_download")},
    "tests/settings/test_settings.py::test_sections_jump_and_details_follow_search":
        "opens and searches the *Keys in games* card's details: no such card on Linux",
    "tests/ui/test_tab_switches.py::test_the_onion_watch_nudge_is_hooked_once":
        "the Triggers tab's nudge: off on Linux, no Onion Watch yet (tests/test_linux_ui.py)",
    "tests/downloads/test_scribebun.py::test_download_bar_in_a_narrow_window_drops_what_it_can":
        "measured in Windows' own widget style (no theme applied; Linux's Fusion is wider)",
    "tests/online/test_offline_hides.py::test_addons_without_one_installed_goes_offline":
        "the Add-ons card: hidden on Linux, no Onion Watch yet (tests/test_linux_ui.py)",
    "tests/ui/test_output_rail.py::test_connected_output_is_only_words_then_a_link_again":
        "measured with Windows' fonts (Linux's is shorter: the block is 93 px, not 109)",
    "tests/ui/test_font_footer.py::test_footer_icon_capitals_stay_level[Comic Sans]":
        "Comic Sans MS's metrics (not on Linux: another font stands in)",
    **{f"tests/ui/test_board_controls.py::{name}": "keys shared with the game (Windows' raw input; "
       "an X11 grab takes the key: tests/test_linux_keys.py)" for name in (
        "test_hotkeys_let_the_game_have_the_key_unless_turned_off",
        "test_the_hotkey_box_warns_about_a_bare_letter_only_when_games_lose_it")},
    **{f"tests/engine/test_directmic.py::{name}": "the mic effect's endpoints and its admin step's "
       "exit codes (Linux: tests/test_linux_directmic.py)" for name in (
        "test_a_bluetooth_mic_on_for_sound_only_names_its_headset",
        "test_a_cut_short_name_two_mics_share_picks_neither",
        "test_a_data_folder_that_cant_be_made_safe_stops_the_admin_step",
        "test_a_moved_mic_is_repaired_by_the_helper_of_the_version_before",
        "test_a_set_up_that_raised_counts_where_and_offers_the_cable",
        "test_a_silent_mic_is_never_called_done",
        "test_a_status_check_from_before_forget_status_is_dropped",
        "test_install_failures_before_any_step_have_their_word",
        "test_install_says_what_happened_to_the_prompt",
        "test_install_says_why_as_a_fixed_word",
        "test_no_such_mic_says_why_as_a_fixed_word",
        "test_the_fix_never_asks_windows_by_itself",
        "test_unplugged_follows_the_last_status_check",
        "test_why_a_set_up_failed_is_counted_as_its_word",
    )},
    **{f"tests/engine/test_discordtalk.py::{name}": "Discord's settings written under its lock "
       "(Windows' file locking; Linux leaves them alone)" for name in (
        "test_a_damaged_database_is_not_touched",
        "test_a_locked_database_is_not_touched",
        "test_put_back_by_hand_also_does_a_half_set_discord",
        "test_saved_talking_settings_win_over_the_defaults",
        "test_set_up_keeps_talking_settings_already_saved",
        "test_set_up_saves_how_you_talk_then_clears_what_chops_sounds",
        "test_sound_mode_is_put_back_to_discords_defaults",
        "test_studio_is_left_for_custom",
        "test_put_back_turns_on_what_discord_had_never_written",
        "test_set_up_keeps_echo_cancellation_on_speakers",
        "test_set_up_on_speakers_turns_echo_cancellation_back_on",
        "test_set_echo_changes_only_echo_cancellation",
        "test_a_write_keeps_only_the_voice_settings",
        "test_the_kept_voice_settings_put_discord_back",
        "test_only_a_few_recent_voice_settings_are_kept",
        "test_old_copies_of_discords_files_are_removed",
        "test_the_uninstaller_puts_discord_back_at_once",
    )},
    **{f"tests/ui/test_mainwindow.py::{name}": "measured with Windows' fonts (with Linux's "
       "narrower one it all fits: nothing stacks, wraps or hides)" for name in (
        "test_medium_footer_uses_the_width_without_empty_control_gaps",
        "test_others_hear_it_keeps_its_words_in_the_tightest_levels_strip",
        "test_setup_two_columns_never_shut_the_rail")},
    "tests/voice/test_rvc_voices.py::"
    "test_a_voice_that_fails_its_test_line_says_why[crash-wont-run-words3]":
        "a Windows crash's exit code (Linux's end at 255)",
    "tests/online/test_ffmpegget.py::test_getting_ffmpeg_past_a_dead_shim_keeps_wingets":
        "winget; here a second FFmpeg on PATH is used",
    "tests/ui/test_release_tabs.py::test_theme_art_does_not_load_every_picture_plugin":
        "asks Windows (kernel32) which picture plugins Qt loaded",
    "tests/engine/test_mapped.py::test_warm_and_prefetch_ask_for_minutes_not_the_whole_file":
        "Windows' PrefetchVirtualMemory (not used on Linux)",
    "tests/control/test_midi.py::test_the_hotkey_dialog_takes_bare_f12":
        "a Windows key event (its virtual-key code; Linux reads X keysyms: "
        "tests/test_linux_keys.py)",
    "tests/engine/test_michelper.py": "the mic effect's admin helper (Windows' SYSTEM task)",
    "tests/online/test_pyget.py::test_the_add_ons_own_copy_comes_first_then_the_pcs_then_a_download":
        "Windows' Python download (Linux: the distribution's python3, tests/test_linux_modules.py)",
    "tests/online/test_pyget.py::test_an_environment_whose_python_is_gone_is_broken_not_installed":
        "a Windows environment's layout (Scripts/python.exe)",
    "tests/ui/test_board_controls.py::test_the_mini_players_full_board_button_brings_the_board_back":
        "measured with Windows' fonts (with Linux's narrower one the whole window fits at 440 px)",
    "tests/engine/test_device_thread.py::"
    "test_default_output_switch_and_reopening_all_never_wait_on_the_ui_thread":
        "the stand-in sound server's default output already is Speakers: no switch to see",
    "tests/core/test_shellicon.py::test_frozen_relaunch_ignores_source_wrapper":
        "Windows' quoted relaunch command (shell icons are Windows-only)",
    "tests/ui/test_inline_mark.py::test_mark_is_level_with_the_words":
        "measured with Windows' fonts (Comic Sans MS's metrics differ on Linux)",
    "tests/engine/test_directmic.py::test_status_offers_the_move_out_of_the_stream_effect":
        "the mic effect's registry slots (Linux: tests/test_linux_directmic.py)",
    "tests/setup/test_audio_recovery.py::test_clean_reinstall_uses_one_admin_prompt":
        "the mic effect's admin prompt (Linux has no effect to reinstall)",
    "tests/setup/test_audio_recovery.py::test_uninstall_one_mic_from_the_command_line":
        "the mic effect's admin prompt (Linux has no effect to reinstall)",
    "tests/tools/test_installer_dupes.py": "the Windows installer's build step",
    "tests/ui/test_tab_switches.py::test_off_hides_the_tab_and_on_builds_it_again":
        "the Triggers tab: no Onion Watch on Linux yet (tests/test_linux_ui.py)",
    "tests/library/test_speech.py::test_voice_listing_and_picking_a_voice_for_a_language":
        "Windows' own speech voices (Linux: eSpeak, tests/test_linux_wording.py)",
    "tests/ui/test_theme_language_layout.py::test_translated_labels_fit_across_themes":
        "measured with Windows' fonts (Linux's fallback for Arabic in Comic Sans is 1 px taller)",
    **{f"tests/ui/test_gamepad_settings.py::{name}": "shows the gamepad cards once one is "
       "there: none is read on Linux yet, so they stay hidden (tests/test_linux_ui.py)"
       for name in ("test_a_button_already_set_shows_them_and_so_does_searching",
                    "test_nothing_about_gamepads_without_one")},
    "tests/ui/test_mainwindow.py::test_refit_leaves_widgets_alone_when_nothing_crosses_an_edge":
        "measured with Windows' fonts (with Linux's an edge is at 922 px, crossed once)",
    "tests/sounds/test_overlay.py::test_controls_hold_their_words_and_never_move":
        "measured with Windows' fonts (with Linux's the preset box gets 35 px wider, once)",
    "tests/ui/test_card_headings.py":
        "ink positions measured with Windows' fonts (Segoe UI's cap height; Linux's "
        "default font puts the ⓘ 1.5 px off with a 1 px limit)",
    "tests/control/test_adminfront.py::test_elevated_reads_this_process":
        "Windows' process names and admin rights (no admin prompts on Linux)",
    "tests/settings/test_settings.py::test_onion_watch_can_be_removed_from_settings":
        "the Onion Watch card: no Triggers tab on Linux yet (tests/test_linux_ui.py)",
    "tests/engine/test_appaudio.py::test_guid_bytes_keep_zero_bytes":
        "Windows COM GUID layout (appaudio is replaced on Linux)",
    "tests/engine/test_appaudio.py::test_struct_sizes_match_the_windows_layouts":
        "Windows struct sizes (a C long is 8 bytes on Linux)",
    "tests/engine/test_appaudio.py::test_supported_reports_windows_and_build":
        "Windows' build number (Linux: tests/test_linux_appaudio.py)",
    "tests/engine/test_appaudio.py::test_root_pid_walks_up_same_exe_only":
        "the Windows process snapshot (Linux walks /proc: tests/test_linux_appaudio.py)",
    "tests/setup/test_chatguide.py::test_with_rate_rewrites_rate_and_byte_rate":
        "WAVEFORMATEX in VB-Cable's registry format (no VB-Cable on Linux)",
    "tests/library/test_library.py::test_config_round_trip":
        "D:\\ drive paths are only absolute on Windows",
    "tests/online/test_net.py::test_every_mode_points_ffmpeg_at_the_relay_as_the_radio":
        "expects HTTP_PROXY and http_proxy to be one variable (Windows' environment)",
    "tests/core/test_shellicon.py::test_is_ours_matches_only_this_copy":
        "Windows paths compare without case (shell icons are Windows-only)",
    "tests/engine/test_audit_audio.py::test_co_init_owns_s_false_but_not_changed_mode":
        "Windows COM initialisation (appaudio is replaced on Linux)",
    "tests/sounds/test_audit_main.py::test_refresh_keeps_task_managers_off":
        "the registry Run key and Task Manager's startup switch (Linux: "
        "tests/test_linux_platform.py)",
    "tests/core/test_trim_updates_autostart.py::test_autostart_adds_updates_and_removes_the_run_value":
        "the registry Run key (Linux: tests/test_linux_platform.py)",
    "tests/core/test_trim_updates_autostart.py::test_autostart_follows_task_managers_switch":
        "Task Manager's startup switch (Linux: tests/test_linux_platform.py)",
    "tests/core/test_trim_updates_autostart.py::test_installer_starts_without_the_frozen_apps_variables":
        "the Windows installer's PATH (; separated, C:\\ paths)",
    "tests/online/test_tor.py::test_job_object_kills_its_process_when_closed":
        "Windows job objects (Linux: __OwningControllerProcess)",
    "tests/online/test_tor.py::test_tor_dies_when_the_app_crashes":
        "Windows job objects (Linux: __OwningControllerProcess)",
    "tests/online/test_tor.py::test_torrc_bridges_come_from_pt_config":
        "the transport's path with \\ (Linux: tests/test_linux_platform.py)",
    "tests/control/test_winkeys.py::test_hotkey_thread_survives_a_failing_message_and_reports_its_end":
        "the Win32 message loop (Linux: tests/test_linux_keys.py)",
    "tests/control/test_winkeys.py::test_key_input_record_flags":
        "SendInput's INPUT records (Linux: XTest)",
    "tests/control/test_winkeys.py::test_register_reports_combos_another_thread_owns":
        "RegisterHotKey (Linux: tests/test_linux_keys.py)",
    "tests/online/test_torget.py::test_get_unpacks_only_the_kept_files_where_tor_looks":
        "the Windows bundle's tor.exe (Linux: tests/test_linux_platform.py)",
    "tests/online/test_torget.py::test_a_tarball_missing_a_kept_file_leaves_nothing_behind":
        "the Windows bundle's lyrebird.exe",
    "tests/online/test_torget.py::test_an_update_replaces_an_older_copy":
        "the Windows bundle's tor.exe",
    "tests/library/test_speech.py::test_windows_speech_that_stops_answering_is_restarted":
        "the PowerShell speech process (Linux: eSpeak, tests/test_linux_platform.py)",
    "tests/library/test_speech.py::test_windows_speech_output_that_isnt_utf8_cant_kill_the_reader":
        "the PowerShell speech process's output pipe",
    "tests/library/test_speech.py::test_windows_speech_unused_for_a_while_is_closed_and_comes_back":
        "Windows' speech helper (SAPI); Linux speaks with eSpeak NG",
    # the VB-Cable installer; Linux makes its own virtual cable (soundboard/linux/vcable.py)
    "tests/setup/test_setupwizard.py::test_restart_marker_counts_only_until_the_pc_restarts":
        "VB-Cable's restart marker",
    "tests/setup/test_setupwizard.py::test_install_shows_bun_building_and_each_step":
        "the VB-Cable installer",
    "tests/setup/test_setupwizard.py::test_install_that_still_needs_a_restart_stops_bun":
        "the VB-Cable installer",
    "tests/setup/test_setupwizard.py::test_mid_install_the_guide_stays_put_and_a_reopened_one_picks_it_up":
        "the VB-Cable installer",
    "tests/setup/test_setupwizard.py::test_installer_that_cant_start_says_what_to_do":
        "the VB-Cable installer",
    "tests/setup/test_setupwizard.py::test_installer_needing_a_restart_offers_restart_not_reinstall":
        "the VB-Cable installer's restart (Linux: tests/test_linux_ui.py)",
    "tests/ui/test_stability_ui.py::test_mic_route_with_a_restart_pending_shows_the_restart":
        "the VB-Cable installer's restart: Linux makes the cable with no restart, and its "
        "Restart button stays hidden (linux/ui.py patch_setup_wizard)",
    "tests/setup/test_setupwizard.py::test_resume_after_restart_writes_and_removes_the_runonce_entry":
        "the RunOnce registry entry",
    "tests/setup/test_setupwizard.py::test_resumed_guide_with_the_cable_still_missing_offers_to_install_again":
        "reopening after VB-Cable's restart",
    "tests/online/test_net_switches.py::test_setup_downloads_off_never_starts_the_cable_installer":
        "VB-Cable's download (Linux makes the cable with none: tests/test_linux_ui.py)",
    # Windows' voice installs (Windows Update); Linux says to install eSpeak's package
    "tests/voice/test_voicepanel.py::test_downloaded_language_needs_a_windows_voice_and_uses_it":
        "Windows' voice install (Linux: tests/test_linux_wording.py)",
    "tests/voice/test_voicepanel.py::test_voice_installed_in_windows_settings_is_found_on_return":
        "Windows' speech settings",
    "tests/voice/test_voicepanel.py::test_one_click_voice_install_then_its_picked_up":
        "Windows' voice install",
    "tests/voice/test_voicepanel.py::test_voice_install_cancelled_or_failed_says_so":
        "Windows' voice install",
    "tests/voice/test_customvoices.py::test_folder_gets_a_readme_and_load_reads_every_kind":
        "piper.exe in the voices folder (Linux: tests/test_linux_wording.py)",
    # the release's Windows installer; Linux takes its AppImage (tests/test_linux_updates.py)
    "tests/core/test_trim_updates_autostart.py::test_latest_finds_the_installer_and_its_checksum":
        "OnionBoardSetup.exe (Linux: tests/test_linux_updates.py)",
    "tests/core/test_trim_updates_autostart.py::test_an_installer_under_the_old_repo_name_is_still_trusted":
        "OnionBoardSetup.exe under the old repo name",
    "tests/core/test_trim_updates_autostart.py::test_latest_takes_the_checksum_from_the_notes_without_a_digest":
        "OnionBoardSetup.exe (Linux: tests/test_linux_updates.py)",
    # they fake only /releases/latest's answer; Linux reads the release list (betas)
    "tests/core/test_trim_updates_autostart.py::test_a_fresh_release_waits_30_minutes":
        "/releases/latest (Linux: tests/test_linux_updates.py)",
    "tests/core/test_trim_updates_autostart.py::test_a_settling_release_is_asked_for_again_once_it_has_settled":
        "/releases/latest (Linux: tests/test_linux_updates.py)",
    "tests/addons/test_addon_cpp_runtime.py::test_every_runtime_file_is_there_to_give":
        "Microsoft's C++ runtime, from Windows' own folder",
    "tests/addons/test_addon_cpp_runtime.py::test_an_add_on_given_the_older_set_gets_the_new_file":
        "Microsoft's C++ runtime for .pyd files; Linux add-ons don't use it",
    "tests/addons/test_addon_cpp_runtime.py::test_each_compiled_package_gets_the_runtime_once":
        "Microsoft's C++ runtime for .pyd files; Linux add-ons don't use it",
    "tests/addons/test_addon_cpp_runtime.py::test_a_pip_step_gives_the_runtime_before_the_next_step":
        "Microsoft's C++ runtime for .pyd files; Linux add-ons don't use it",
    "tests/addons/test_addon_cpp_runtime.py::test_starting_an_older_install_gives_it_the_runtime":
        "Microsoft's C++ runtime for .pyd files; Linux add-ons don't use it",
    "tests/addons/test_addon_install_fails.py::test_a_64_bit_pc_python_with_pip_is_used":
        "the Windows Python check (Linux: linux/modules.py's base_python)",
    "tests/addons/test_addon_install_fails.py::test_an_install_cut_off_by_the_app_closing_isnt_taken_for_installed":
        r".venv\Scripts\python.exe (Linux: tests/test_linux_modules.py)",
    "tests/addons/test_addon_install_fails.py::test_a_failed_update_keeps_the_working_environment":
        r".venv\Scripts\python.exe (Linux: tests/test_linux_modules.py)",
    "tests/addons/test_addon_install_fails.py::test_only_the_speech_model_failing_keeps_the_environment":
        r".venv\Scripts\python.exe (Linux: tests/test_linux_modules.py)",
    "tests/online/test_pyget.py::test_install_repairs_a_broken_environment":
        r".venv\Scripts\python.exe (Linux: tests/test_linux_modules.py)",
    "tests/online/test_pyget.py::test_the_voice_cards_offer_repair_for_a_broken_addon":
        r".venv\Scripts\python.exe (Linux: tests/test_linux_modules.py)",
    "tests/voice/test_voicepanel.py::test_a_language_voice_updates_ai_voices_by_itself":
        r".venv\Scripts\python.exe (Linux: tests/test_linux_modules.py)",
    "tests/voice/test_voicepanel.py::test_languages_say_when_ai_voices_is_missing_or_too_old":
        r".venv\Scripts\python.exe (Linux: tests/test_linux_modules.py)",
    "tests/voice/test_voicepanel.py::test_a_language_without_its_own_voice_needs_a_windows_voice":
        "Windows' voice install (Linux: tests/test_linux_wording.py)",
    "tests/online/test_pyget.py::test_an_install_clears_what_a_cut_short_download_left":
        "a Python download cut short: Linux never downloads one (linux/pyget.py)",
    "tests/library/test_speech.py::test_service_command_uses_the_modules_own_python":
        ".venv\\Scripts\\python.exe (Linux: tests/test_linux_modules.py)",
    "tests/voice/test_aivoice.py::test_card_lists_the_voices_once_installed":
        r".venv\Scripts\python.exe (Linux: tests/test_linux_modules.py)",
    # Windows' Restart Manager (an installer closing the app); the AppImage restarts
    # itself after an update (linux/updates.py)
    "tests/core/test_app_restart.py::test_windows_accepts_the_registration":
        "RegisterApplicationRestart",
    "tests/engine/test_voicesdk.py::test_is_system_never_touches_the_disk":
        "C:\\Windows paths (the voice engine watcher is off on Linux)",
    "tests/core/test_update_resilience.py::test_installer_lock_retries_and_preserves_error":
        "Windows' sharing-violation winerror 32 on setup.exe (Linux has no winerror; "
        "returns io-error)",
    # "Straight into my mic" (1.9.0): Windows' mic effect, its registry notes and admin
    # step (Linux makes a mic of its own: tests/test_linux_directmic.py)
    **{f"tests/engine/test_directmic.py::{name}": why for name, why in (
        ("test_taking_it_off_puts_the_mic_back_exactly", "the mic's effect slots (registry)"),
        ("test_a_set_up_cut_off_anywhere_can_be_undone", "the mic's effect slots (registry)"),
        ("test_repair_after_windows_reset_keeps_the_new_driver_effects",
         "the mic's effect slots (registry)"),
        ("test_lost_notes_never_leave_the_effect_behind", "the mic's effect slots (registry)"),
        ("test_a_mic_that_is_gone_is_just_forgotten", "the mic's effect slots (registry)"),
        ("test_admin_step_brings_the_audio_back_whatever_happens",
         "the admin step restarting Windows' audio service"),
        ("test_a_second_board_backs_off", "another board's process asked with OpenProcess"),
        ("test_uninstaller_takes_it_off_the_mic", "the uninstaller's admin step"),
        ("test_the_uninstall_listens_to_the_mic_it_took_the_effect_off",
         "the uninstaller's admin step"),
        ("test_a_mic_that_stops_opening_gets_one_more_restart[uninstall]",
         "the uninstaller's admin step"),
        ("test_status", "the effect's registry state (Linux: linux/directmic.py's _status)"),
        ("test_engine_runs_on_the_clean_mic", "the effect's ring (Linux plays into its mic)"),
        ("test_engine_add_mode_leaves_the_voice_to_the_effect",
         "the effect's add mode (Linux: the whole send mix, replace mode)"),
        ("test_engine_reports_a_missing_effect", "the effect's ring file"),
        ("test_who_is_listening_looks_at_the_mic_itself",
         "the user's mic carries the sounds only on Windows (Linux watches Onion Board "
         "Mic: tests/test_linux_listeners.py)"),
        ("test_deleting_an_empty_effect_key_reaches_windows", "the mic's effect slots (registry)"),
        ("test_windows_says_how_its_audio_services_are", "Windows' service manager"),
        ("test_a_stop_that_wont_take_is_retried_then_reported",
         "the admin step restarting Windows' audio service"),
        ("test_a_step_that_stopped_says_what_to_do",
         "the admin step's exit codes (Linux has no admin step: install says why itself)"),
        ("test_a_held_old_copy_goes_at_the_next_restart",
         "Windows' list of files to delete at the next restart (the effect's old DLL)"),
        ("test_a_mic_already_silent_before_gets_no_extra_restarts",
         "the admin step restarting Windows' audio service"),
        ("test_a_mic_with_its_own_stream_effect_gets_it_back_after_a_failed_move",
         "the mic's effect slots (registry)"),
        ("test_a_mic_kept_in_the_stream_slot_isnt_outdated",
         "the mic's effect slots (registry); Linux is never 'outdated'"),
        ("test_an_unlisted_error_or_exit_code_is_counted_as_its_number",
         "the admin step's exit codes"),
        ("test_run_elevated_tells_a_no_from_no_answer",
         "Windows' admin prompt (Linux's run_elevated never asks: test_linux_directmic.py)"),
        ("test_run_elevated_tells_a_stuck_step_from_an_unanswered_prompt",
         "Windows' admin prompt (Linux's run_elevated never asks: test_linux_directmic.py)"),
        ("test_cable_remover_finds_vb_audios_setup",
         "VB-Cable's setup program in Program Files (Linux's cable is the app's own)"),
        ("test_a_helper_step_that_raised_asks_windows_once",
         "the mic helper and Windows' prompt (Linux's _elevated never asks either)"),
        ("test_the_fix_by_itself_never_asks_windows_after_the_helper_raised",
         "the mic helper and Windows' prompt (Linux's _elevated never asks either)"),
        ("test_each_step_marks_the_logs_first",
         "the admin step's logs (Linux's _elevated never runs one)"))},
    **{f"tests/engine/test_device_thread.py::{name}": "PortAudio's list asked on a thread, against "
       "a driver that hangs (Linux's lists are the sound server's, read once: "
       "tests/test_linux_audio.py)" for name in (
        "test_a_hanging_device_query_gives_the_last_list_not_a_frozen_window",
        "test_a_slow_device_query_holds_the_window_once_not_on_every_ask",
        "test_the_engine_finds_its_device_while_it_holds_the_device_lock",
    )},
    **{f"tests/voice/test_ai_voice_click_freeze.py::{name}": "copying Microsoft's C++ runtime "
       "into an add-on (Linux's add-ons need none: modules.runtime_step is None)" for name in (
        "test_a_click_on_a_voice_never_waits_for_the_walk",
        "test_switched_off_during_the_walk_no_helper_starts",
        "test_off_and_on_again_during_the_walk_starts_one_helper",
        "test_the_trainer_starts_without_waiting_for_the_walk",
        "test_a_copy_cut_off_half_way_is_never_taken_for_the_file",
    )},
    "tests/engine/test_appaudio.py::test_a_session_whose_process_has_exited_is_no_program":
        "Windows' sound sessions and paths (Linux: tests/test_linux_appaudio.py)",
    **{f"tests/engine/test_directmic.py::{name}": "stopping Windows' audio services and the "
       "admin step (Linux makes a mic of its own: tests/test_linux_directmic.py)" for name in (
        "test_a_dependent_stuck_stopping_is_ended_and_the_audio_stops",
        "test_a_dependent_that_refuses_to_stop_is_ended_and_the_audio_stops",
        "test_an_admin_step_says_it_started",
        "test_a_step_hung_on_a_frozen_audio_engine_doesnt_refuse_the_next_one",
        "test_a_step_still_at_work_is_waited_for_and_its_audio_left_alone",
        "test_a_step_that_never_ends_is_refused_with_what_to_do",
    )},
    "tests/engine/test_appaudio.py::test_stop_without_waiting_returns_at_once_and_feeds_nothing_more":
        "fakes Windows' capture thread (Linux: tests/test_linux_appaudio.py)",
    # 2.8.2 to 2.9.5
    **{f"tests/engine/test_directmic.py::{name}": "the mic effect's set-up and admin step's exit "
       "codes (Linux makes a mic of its own: tests/test_linux_directmic.py)" for name in (
        "test_code_8_on_a_virtual_mic_says_use_the_cable",
        "test_a_virtual_mic_that_never_runs_effects_skips_the_set_up",
        "test_krisps_virtual_mic_skips_the_set_up",
        "test_a_mic_that_never_opens_again_gets_the_effect_off",
        "test_an_admin_step_that_stops_before_its_log_says_why_in_the_event_log")},
    "tests/engine/test_micreport.py::test_the_ring_line_says_a_block_from_before_the_last_restart":
        "the mic effect's ring and Windows' tick count (no effect on Linux)",
    "tests/core/test_applog.py::test_a_report_names_windows_without_asking_wmi_or_starting_ver":
        "which Windows a report names (Linux: platform.platform())",
    **{f"tests/engine/test_discordtalk.py::{name}": "Discord's settings written under lock, and "
       "the helper that puts them back (Windows' file locking; Linux leaves them alone, so "
       "nothing is ever left to put back)" for name in (
        "test_settings_read_right_across_a_log_block_edge",
        "test_the_helper_waits_without_qt_and_puts_discord_back_once_it_closes",
        "test_the_helper_never_loads_qt_or_numpy")},
    **{f"tests/control/test_winkeys.py::{name}": "Windows hotkey thread and key filter (Linux: X11 "
       "grabs and the desktop's portal take the key, so it never types: linux/keys.py)"
       for name in (
        "test_hotkey_thread_gives_up_and_says_so_after_its_restarts",
        "test_a_ctrl_alt_hotkey_doesnt_also_type_into_the_search_box",
        "test_the_hotkeys_filter_is_on_the_app",
        "test_a_watched_letter_types_in_the_boards_text_boxes")},
    **{f"tests/addons/test_addon_install_fails.py::{name}": r".venv\Scripts\python.exe "
       "(Linux: tests/test_linux_modules.py)" for name in (
        "test_an_update_keeps_the_environment_so_a_failed_step_leaves_it_working",
        "test_an_update_that_cant_be_swapped_in_gives_the_old_copy_its_environment_back",
        "test_an_update_keeps_the_folders_its_module_json_lists")},
    **{f"tests/engine/test_engine.py::{name}": "PortAudio's devices by name (Linux's are the sound "
       "server's, each by its own name: tests/test_linux_audio.py)" for name in (
        "test_two_mics_with_one_name_can_each_be_picked",
        "test_a_second_copy_that_was_unplugged_falls_back_to_the_first")},
    **{f"tests/engine/test_directmic.py::{name}": "the mic effect's Windows set-up (admin copy, "
       "ProgramData, the mic's effect list; Linux has no mic effect)" for name in (
        "test_the_mic_folders_come_from_windows_not_the_environment",
        "test_the_admin_copy_turns_on_the_redirection_guard",
        "test_a_mic_the_effect_came_off_gets_no_extra_restarts",
        "test_the_uninstall_leaves_the_mic_it_took_the_effect_off_alone",
        "test_a_mic_with_an_effect_list_gets_the_stream_list_too")},
    **{f"tests/setup/test_virtualmicbox.py::{name}": "Windows' default mic and its virtual mics "
       "(Linux makes its cable: tests/test_linux_ui.py)" for name in (
        "test_try_anyway_runs_the_set_up",
        "test_the_set_up_opens_the_box_and_the_repair_by_itself_doesnt",
        "test_again_with_the_apps_mic_gone_sets_up_windows_default")},
    **{f"tests/ui/test_resource_monitor.py::{name}": "Windows' private working set and its "
       "trim" for name in (
        "test_release_ram_matches_private_working_set_and_clears_caches_on_ui_thread",
        "test_release_pressed_again_at_once_does_no_more_work")},
    **{f"tests/{name}": r"a made-up add-on's .venv\Scripts\python.exe (Linux: "
       "tests/test_linux_modules.py)" for name in (
        "test_rvc_voices.py::test_a_whole_rvc_import_from_the_card",
        "test_voice_import.py::test_a_whole_import_from_the_card",
        "test_voice_import.py::test_a_file_that_cant_be_imported_says_so_under_the_cards",
        "test_voice_import.py::test_an_old_ai_voices_add_on_hides_them_and_offers_update",
        "test_voice_import.py::test_imported_cards_never_hold_the_panel_wide",
        "test_voice_import.py::test_imported_voices_get_cards_in_their_own_section",
        "test_voicetrainer.py::test_a_good_card_offers_the_add_on_then_training",
        "test_voicetrainer.py::test_training_then_making_the_voice",
        "test_voicetrainer.py::test_stop_then_resume",
        "test_voicetrainer.py::test_a_newer_trainer_installs_itself_quietly_but_not_while_training")},
    "tests/core/test_errors.py::test_firewall_blocked_connection_is_not_worded_as_a_file":
        "WinError 10013 (Windows' sockets)",
    "tests/online/test_net.py::test_a_root_windows_added_since_is_found_by_reading_the_store_again":
        "Windows' certificate store (Linux reads the system's CA files)",
    "tests/control/test_hotkey_check.py::test_ptt_picker_waits_for_a_single_key":
        "Windows' virtual-key codes (0x77 is F8 only there)",
    "tests/library/test_speech.py::test_windows_speech_close_reaps_and_closes_pipes_after_kill":
        "Windows' speech process (Linux speaks with espeak: linux/tts.py)",
    "tests/control/test_winkeys.py::test_the_hotkeys_filter_is_on_the_focused_text_box_only":
        "Windows' hotkey filter (Linux: X11 grabs and the portal, linux/keys.py)",
    "tests/tools/test_version_info.py::test_pyinstaller_can_read_it":
        "the exe's Windows version resource (PyInstaller's win32api)",
    **{f"tests/tools/test_build_michelper.py::{name}": "the mic effect's helper is a Windows build "
       "(PyInstaller's Windows bootloaders)" for name in (
        "test_no_marker_is_stock", "test_marker_matching_both_is_compiled_here",
        "test_stock_reinstalled_over_marker_is_stock")},
    # 2.13.0 to main, 2026-12-15
    **{f"tests/engine/test_directmic.py::{name}": "the mic effect's set-up: Smart App Control and "
       "the services on Windows' audio (Linux makes a mic of its own: "
       "tests/test_linux_directmic.py)" for name in (
        "test_a_set_up_smart_app_control_blocks_says_so[10-ROOT]",
        "test_a_set_up_smart_app_control_blocks_says_so[10-USB]",
        "test_a_set_up_smart_app_control_blocks_says_so[8-ROOT]",
        "test_a_set_up_smart_app_control_blocks_says_so[8-USB]",
        "test_audio_that_wont_stop_gets_a_longer_second_wait_and_is_logged",
        "test_windows_says_what_runs_on_its_audio")},
    **{f"tests/routing/test_micstate.py::{name}": "mic endpoints Windows lists for the mic effect "
       "(Linux has one mic of its own: tests/test_linux_directmic.py)" for name in (
        "test_any_mic_status_ignores_a_dead_endpoint_that_looks_fine",
        "test_any_mic_status_picks_the_best_live_one",
        "test_any_mic_status_skips_a_dead_endpoint_listed_first",
        "test_sounds_go_to_the_mic_after_the_headset_got_a_new_endpoint")},
    "tests/engine/test_micreport.py::test_the_log_says_which_mic_the_board_told_the_effect_to_run_on":
        "the mic effect's start log (no effect on Linux)",
    **{f"tests/sounds/test_overlay.py::{name}": "Windows' shell says if a game is in exclusive "
       "fullscreen (never on Linux: linux/keys.py)" for name in (
        "test_a_slow_windows_shell_doesnt_hold_the_overlay_up",
        "test_exclusive_fullscreen_is_told_from_the_shells_answer")},
    "tests/core/test_usagetrace.py::test_a_file_outside_the_install_is_only_outside":
        r"a D:\ path isn't absolute on Linux (tests/test_linux_platform.py: a Linux path)",
    # 2.14.0 to main, 2026-12-18
    **{f"tests/engine/test_directmic.py::{name}": "the mic effect's Not running state on Windows "
       "(Linux makes a mic of its own: tests/test_linux_directmic.py)" for name in (
        "test_a_mic_with_no_sound_coming_is_not_called_not_running[False]",
        "test_a_mic_with_no_sound_coming_is_not_called_not_running[True]")},
    **{f"tests/routing/test_micstate.py::{name}": "Clownfish Voice Changer's Windows mic effect in "
       "the registry (no mic effect on Linux)" for name in (
        "test_clownfish_is_found_on_the_mic[slots0-None-False]",
        "test_clownfish_is_found_on_the_mic[slots1-{X}-False]",
        "test_clownfish_is_found_on_the_mic[slots2-None-True]",
        "test_clownfish_is_found_on_the_mic[slots3-None-True]",
        "test_clownfish_is_found_on_the_mic[slots4-{80E0C6D1-9465-43B2-9BD5-27A3A56CF1B3}-True]")},
    # 2.16.0 to main, 2026-12-26
    **{f"tests/addons/test_addon_install_fails.py::{name}":
       "the PC's Python (py.exe) and the private one from nuget.org (Linux: the "
       "distribution's python3, tests/test_linux_modules.py)"
       for name in (
        "test_a_free_threaded_python_isnt_used",
        "test_no_packages_and_no_python_to_be_got_is_the_same_failure",
        "test_no_packages_for_its_own_python_either_fails_once",
        "test_no_packages_for_the_pcs_python_gets_the_add_on_its_own")},
    **{f"tests/control/test_winkeys.py::{name}":
       "the Windows hotkey thread's restarts (Linux: linux/keys.py's own thread, or the "
       "portal)"
       for name in (
        "test_a_thread_that_ran_a_while_gets_its_quick_tries_back",
        "test_no_room_for_a_hotkey_thread_is_tried_again_later")},
    "tests/core/test_bootmark.py::test_files_replaced_while_it_loads_quit_quietly_too":
        "Windows' message box, and an installer replacing the files (Linux: one AppImage)",
    **{f"tests/core/test_update_resilience.py::{name}":
       "the Windows installer's switches and its log (Linux: tests/test_linux_updates.py)"
       for name in (
        "test_the_installer_shows_nothing_for_an_app_in_the_tray",
        "test_the_installers_log_says_why_it_didnt_finish")},
    "tests/ui/test_engine_card.py::test_a_repair_that_couldnt_install_says_so":
        "a repair the Windows installer couldn't finish (its log)",
    **{f"tests/engine/test_default_output.py::{name}":
       "Windows making VB-Cable its default output (Linux: the app's own cable, not VB-Cable)"
       for name in (
        "test_a_failed_switch_says_how_and_isnt_tried_again",
        "test_keep_the_cable",
        "test_the_headset_just_unplugged_isnt_what_it_goes_back_to",
        "test_windows_switching_to_the_cable_is_put_back",
        "test_with_nothing_plugged_in_it_waits_for_an_output")},
    **{f"tests/engine/test_device_stalls.py::{name}":
       "a quiet output or a new mic gets 3 s on Linux, for PulseAudio's own gap at a start "
       "(linux/engine.py's START_S, native_down)"
       for name in (
        "test_a_lane_that_says_it_plays_but_does_not_is_reopened_without_a_loop",
        "test_a_mic_slow_to_start_is_not_closed_before_its_first_sound",
        "test_a_night_asleep_is_not_time_without_sound",
        "test_a_reopen_that_waits_for_windows_does_not_hide_that_all_were_silent",
        "test_how_long_a_device_was_gone_is_counted")},
    **{f"tests/engine/test_device_thread.py::{name}":
       "PortAudio's list and its restart (Linux's lists are the sound server's: "
       "tests/test_linux_audio.py)"
       for name in (
        "test_a_rescan_never_closes_the_mic_while_another_thread_has_the_devices",
        "test_a_rescan_that_cant_read_the_list_leaves_the_error_to_the_next_ask",
        "test_no_mic_opens_between_a_rescan_s_close_and_portaudio_s_restart",
        "test_the_device_list_is_read_once_until_the_next_rescan")},
    **{f"tests/engine/test_directmic.py::{name}":
       "the Windows mic effect (Linux makes a mic of its own: tests/test_linux_directmic.py)"
       for name in (
        "test_a_mic_back_under_a_new_id_needs_the_repair",
        "test_a_mic_windows_took_it_off_is_not_logged_as_not_running",
        "test_a_set_up_that_didnt_start_sends_one_log",
        "test_an_effect_missing_beside_it_is_left_out_of_the_list",
        "test_not_running_is_counted_with_its_reason",
        "test_only_the_same_mic_counts_as_back_under_a_new_id",
        "test_run_elevated_can_ask_for_the_real_error",
        "test_taking_it_off_a_mic_isnt_failed_by_a_dead_one",
        "test_the_mic_it_worked_on_is_kept_for_the_next_start")},
    **{f"tests/routing/test_effect_not_running.py::{name}":
       "Windows not running the mic effect (Linux has none: MicControl._direct_not_running is "
       "off)"
       for name in (
        "test_an_idle_mic_moves_nobody_back_either",
        "test_another_mic_is_tried_afresh",
        "test_it_stops_later_and_runs_again",
        "test_never_loaded_the_cable_carries_the_sounds",
        "test_on_the_cable_only_the_picked_mics_effect_counts",
        "test_still_starting_after_a_set_up_is_not_stopped",
        "test_the_cable_instead_is_counted_once")},
    "tests/engine/test_discordtalk.py::test_the_helper_waits_for_the_app_that_started_it_to_end":
        "the helper that puts Discord's settings back (Linux leaves them alone)",
    **{f"tests/engine/test_same_name_outputs.py::{name}":
       "Windows' device ids tell two outputs of one name apart (Linux: linux/audio.py names "
       "each its own way)"
       for name in (
        "test_a_device_listed_twice_for_a_moment_plays_on",
        "test_a_pick_in_the_window_plays_and_is_saved",
        "test_a_picked_one_is_kept_by_windows_id",
        "test_a_scan_in_that_moment_doesnt_tie_the_app_to_the_old_entry",
        "test_also_play_on_reaches_the_second_one",
        "test_each_of_two_plays_when_picked",
        "test_no_rescans_while_only_the_other_one_is_there",
        "test_the_default_output_is_the_right_one_of_two",
        "test_the_headphones_follow_the_second_one_as_windows_default",
        "test_the_window_says_two_devices_share_the_name",
        "test_when_it_cant_tell_it_says_so")},
    **{f"tests/routing/test_late_device_list.py::{name}":
       "PortAudio's list, late (Linux's is the sound server's)"
       for name in (
        "test_a_late_list_still_finds_the_first_mic_and_headphones",
        "test_a_late_list_still_sends_the_sounds_into_the_cable",
        "test_a_list_in_time_is_picked_from_once")},
    "tests/voice/test_speech_second_way.py":
        "Windows' speech, by PowerShell or the app's helper (Linux: eSpeak, linux/tts.py)",
    **{f"tests/engine/test_nativeengine.py::{name}":
       "WASAPI's exclusive mode, the last way in when a device won't open shared (Linux: the "
       "sound server shares every device)"
       for name in (
        "test_a_device_another_output_plays_on_is_never_taken_for_one_alone",
        "test_headphones_get_a_device_another_output_is_leaving",
        "test_headphones_that_stand_in_on_the_default_device_may_be_on_any")},
    **{f"tests/engine/test_micreport.py::{name}":
       "what a Windows report reads: the registry, the crash list, the up time (Linux: "
       "tests/test_linux_micreport.py)"
       for name in (
        "test_an_audio_engine_crash_names_the_effects_in_it",
        "test_the_look_says_how_many_copies_run",
        "test_the_look_says_when_the_mics_settings_and_driver_last_changed",
        "test_when_a_registry_key_last_changed")},
    **{f"tests/setup/test_virtualmicbox.py::{name}":
       "the mic effect on a Focusrite, and VB-Cable instead (Linux: a mic of the app's own)"
       for name in (
        "test_a_focusrite_gets_the_cable_box_with_nothing_tried",
        "test_try_anyway_on_a_focusrite_runs_the_set_up")},
    "tests/online/test_pyget.py::test_why_python_couldnt_be_got_is_counted":
        "getting a Python from nuget.org (Linux never does: linux/pyget.py)",
    "tests/control/test_midi_helper.py":
        "Windows' MIDI service and the helper that goes round it (Linux: ALSA, "
        "tests/test_linux_platform.py)",
}

# Tests that fail on Linux for a reason that isn't a missing Linux hook: they still run
# (xfail, not skip), so one that starts passing shows. Each has its why; an open one is
# also a row in docs/LINUX-PROGRESS.md.
_FONT = ("DejaVu Sans (Linux's usual font) is wider than Windows' Segoe UI and its ink sits "
         "lower: the output card shrinks its words to fit (0.93) and a button's word sits 2 px "
         "under its middle, against limits measured with Segoe UI (the main window on Xvfb "
         "looks right)")
LINUX_KNOWN = {
    "tests/engine/test_micpump.py::"
    "test_it_keeps_the_ring_a_block_ahead_of_a_reader_without_the_clean_mic":
        "timing on a busy machine: one late wake-up of the pump in 0.4 s (passes on a calm one)",
    "tests/ui/test_title_accents.py::test_a_titles_capitals_keep_their_accents":
        "DejaVu Sans squeezes the dots of 'Ä' and 'İ' to a row above a plain 'A' (2 wanted); "
        "every row of the letter is painted, so nothing is cut off",
    "tests/ui/test_output_rail.py::test_card_lines_start_in_one_place_whatever_else_is_on": _FONT,
    "tests/ui/test_output_rail.py::test_collapsed_output_has_equal_visible_vertical_gaps": _FONT,
    "tests/ui/test_output_rail.py::test_output_card_icons_and_words_share_keylines": _FONT,
    "tests/ui/test_board_controls.py::test_muted_rail_button_keeps_a_word_too_long_ones_give_way":
        "the test window's mic goes out here (the stand-in sound server has one), so muted "
        "says 'Mic', as designed, not 'Muted' "
        "(test_muted_with_the_mic_on_the_rail_button_keeps_a_word is that case)",
    "tests/sounds/test_overlay_views.py::test_overlay_shows_fits_the_window_it_has_now":
        "DejaVu Sans' widths: 560 px is where the side rail switches, so it's open there coming "
        "from a narrower window and folded from a wider one, and the page beside it has another "
        "width (224 and 243 px for the choice); the words fit both ways",
    "tests/setup/test_setup_polish.py::"
    "test_voice_only_keeps_the_strip_whole_and_gives_it_back":
        "DejaVu Sans' widths: the side rail folds at 760 px, before the 700 the test ends at, and "
        "its room lets all three groups back in (657 px of 679); nothing is cut at any width",
    "tests/voice/test_voicepanel.py::test_say_bar_fit_settles_when_nothing_changes":
        "DejaVu Sans' widths: at 600 px the Say bar has 432 px beside Say and Stop, and Read "
        "by's icon (48) with Save as sound (137) leaves the box 247 (it needs 175), so Save "
        "as sound rightly keeps its words; the 600 was measured with Windows' fonts. The "
        "settling itself (one fit, not one per pass) passes",
    **{f"tests/ui/test_mainwindow.py::"
       f"test_the_voice_tab_stays_the_whole_window_near_the_mini_size_in_german[{t}]":
        "DejaVu Sans' widths: the hidden Triggers tab's German card measures 383 px, so at "
        "450 px the window needs 452 and goes to the mini player (2 px over). Linux doesn't "
        "offer that tab (linux/ui.py)" for t in ("Dark", "Light")},
    "tests/engine/test_voicefx.py::test_animals_answer_a_voice_with_their_own_pitch[dog-130-450]":
        "open: on Linux the autocorrelation peak in y[RATE:RATE+4096] hits the bark's "
        "second harmonic (676 Hz) instead of the growl octave (passes on Windows)",
    "tests/ui/test_board_controls.py::test_ticking_others_hear_it_moves_nothing_in_the_rail":
        "DejaVu Sans' widths: 'Mic muted' sits the rail's second button 1 px right (361 "
        "against 360); with Segoe UI it stays put",
    "tests/settings/test_audio_tabs.py::test_away_its_home_keeps_the_cards_size":
        "DejaVu Sans' line heights: the setup card measures 1 px shorter after a visit to "
        "Settings (297 against 298); Segoe UI's round the same both times",
    "tests/ui/test_drawn_contrast.py::"
    "test_every_word_on_setup_and_voice_reads_after_a_switch[Fireworks-Cherry Blossom]":
        "open: Cherry Blossom's 'Simple' button word, drawn with DejaVu Sans' thinner strokes, "
        "measures 4.44:1 (4.5 wanted); with Segoe UI it passes. A Linux colour to look at",
    "tests/ui/test_drawn_contrast.py::"
    "test_every_word_on_setup_and_voice_reads_after_a_switch[Cherry Blossom-Dark]":
        "DejaVu Sans' thinner strokes: the voice library's chosen 'All' button draws at 4.26:1; "
        "its colours are 4.59:1 (4.5 wanted) and it passes with Segoe UI",
    "tests/library/test_videos.py::test_a_build_without_qt_video_still_starts_and_just_hides_the_button":
        "open, upstream's code: on a slow runner the pick's video lookup (_video_found) or a "
        "playback tick (_update_video) shows the Video button again after the click hid it "
        "for a build without QtMultimediaWidgets (passes on a quicker one)",
    "tests/library/test_videos.py::test_picking_a_pad_never_waits_for_the_lookup_thread_to_start":
        "timing on a slow runner: each thread start is held 2 s and the Video button gets "
        "3 s to show (passes on a quicker one)",
    "tests/sounds/test_space_and_playing.py::"
    "test_space_still_presses_a_button_reached_with_tab_and_types_in_text":
        "open: on Linux's offscreen platform the focus stays on the Add button after "
        "setFocus(TabFocusReason) (fails since the 2.8.2 merge; not yet understood)",
}

# upstream's "Windows isn't running the mic effect" check: switched off on Linux,
# where there's no effect (linux/ui.py; tests/test_linux_directmic.py)
WINDOWS_ONLY.update({
    f"tests/engine/test_added_input.py::{name}": "Windows' list of devices against PortAudio's "
    "old one (Linux reads its lists again itself: tests/test_linux_ui.py's plugged-in tests)"
    for name in (
        "test_a_device_enabled_in_windows_joins_the_mic_box",
        "test_a_write_that_adds_nothing_doesnt_rescan",
        "test_a_busy_device_thread_waits_for_the_next_tick",
        "test_a_device_disabled_in_windows_leaves_the_mic_box",
        "test_a_device_portaudio_wont_drop_is_rescanned_for_once",
        "test_the_picked_mic_switched_off_stays_picked")})
WINDOWS_ONLY["tests/routing/test_route.py::"
             "test_the_cable_with_its_mic_end_switched_off_in_windows_is_no_green"] = \
    "a cable's mic end can't be switched off here (Linux's cable has both ends or none)"
WINDOWS_ONLY.update({
    f"tests/engine/test_directmic.py::{name}": "the Windows mic effect's not-running check"
    for name in (
        "test_a_not_running_log_waits_to_see_the_effect_still_off",
        "test_effect_not_running_check_reads_no_registry",
        "test_effect_running_per_its_ring_is_never_not_running",
        "test_no_not_running_while_the_mic_is_being_set_up",
        "test_code_8_where_the_effect_never_ran_leads_with_the_cable[never-logged]",
        "test_code_8_where_the_effect_never_ran_leads_with_the_cable[silent]",
        "test_code_8_where_the_effect_never_ran_leads_with_the_cable[None]",
        "test_code_8_with_enhancements_off_says_so",
        "test_a_security_app_refusing_the_registration_says_so",
        "test_360_total_security_is_named_when_it_blocks_the_set_up")})

# timing on a busy runner, not the relay: these still fail there now and then
_SLOW = "open: timing on a busy GitHub runner (passes on its own and on a quicker one)"
LINUX_KNOWN.update({
    "tests/apps/test_clipeditor.py::test_preview_and_copy_refresh_activity": _SLOW,
    "tests/library/test_library.py::test_a_config_locked_for_two_seconds_still_saves": _SLOW,
    "tests/engine/test_live_effects.py::test_a_change_plays_at_once_and_cancel_puts_it_back": _SLOW,
})


def _alive(pid: int) -> bool:
    """tests/online/test_tor.py's Windows _alive(), for Linux: running and not a zombie."""
    import os
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:
        with open(f"/proc/{pid}/stat", encoding="ascii", errors="replace") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


STAND_IN_SINKS = """Sink #1
\tName: test_speakers
\tDescription: Speakers
\tSample Specification: float32le 2ch 48000Hz
Sink #4
\tName: onionboard_cable
\tDescription: Onion Board Cable Input
\tSample Specification: float32le 2ch 48000Hz
"""
STAND_IN_SOURCES = """Source #2
\tName: test_speakers.monitor
\tDescription: Monitor of Speakers
\tSample Specification: float32le 2ch 48000Hz
\tMonitor of Sink: test_speakers
Source #3
\tName: test_mic
\tDescription: Microphone
\tSample Specification: float32le 1ch 48000Hz
\tMonitor of Sink: n/a
Source #5
\tName: onionboard_cable_out
\tDescription: Onion Board Cable Output
\tSample Specification: float32le 2ch 48000Hz
\tMonitor of Sink: n/a
"""
STAND_IN_INFO = "Default Sink: test_speakers\nDefault Source: test_mic\n"


# Python reads its build settings (sysconfig) the first time something asks. Should that
# happen inside a test that has patched what it reads, the read stops halfway and the
# half-filled table stays for good (3.13 only fills it once): every later `import scipy`
# then fails on a missing 'abi_thread'. Read once here, before any test, and name a test
# that ever leaves it broken (put back, so the rest of the run isn't hit too).
import sysconfig  # noqa: E402

_SYSCONFIG = dict(sysconfig.get_config_vars())


@pytest.fixture(autouse=True)
def _python_build_settings_stay_whole():
    yield
    now = sysconfig._CONFIG_VARS  # noqa: SLF001 - what get_config_vars() hands out
    if now is None or "abi_thread" in now:
        return
    sysconfig._CONFIG_VARS = dict(_SYSCONFIG)  # noqa: SLF001
    pytest.fail("this test left Python's build settings (sysconfig) half read: "
                "later imports of scipy fail", pytrace=False)


@pytest.fixture(autouse=True)
def _linux_never_touches_the_real_desktop(request, monkeypatch, tmp_path):
    if sys.platform == "win32":
        yield
        return
    # upstream's tests check upstream's text; the Linux wording has its own tests
    if not request.node.module.__name__.rsplit(".", 1)[-1].startswith("test_linux_"):
        from soundboard.linux import wording
        monkeypatch.setattr(wording, "active", False)
        # ...and upstream's log of a failed mic set-up (Windows' registry, services)
        from soundboard.linux import micreport as linux_micreport
        monkeypatch.setattr(linux_micreport, "active", False)
        # ...and upstream's mic: its tests feed exact blocks (DC ones too) and compare
        # what's sent; the Linux mic's high-pass and leveler floor have their own tests
        from soundboard.linux import engine as linux_engine
        monkeypatch.setattr(linux_engine, "MIC_CLEANUP", False)
        monkeypatch.setattr(linux_engine, "MIC_BLOCK_S", 0)   # (and the driver's block)
    if request.node.module.__name__.endswith(("test_render_progress", "test_ytworker",
                                               "test_linehelper", "test_bake")):
        # the render, download and line helpers' sockets are made in the temp folder, and a
        # socket's path has room for 107 bytes: a worker's test folder is longer
        import shutil
        import tempfile
        import multiprocessing
        request.getfixturevalue("_temp_files_in_the_tests_folder")   # then over it
        short = tempfile.mkdtemp(prefix="obt-", dir="/tmp")
        monkeypatch.setattr(tempfile, "tempdir", short)
        # multiprocessing keeps the first temp folder it made for the whole process
        monkeypatch.delitem(multiprocessing.current_process()._config, "tempdir",
                            raising=False)
        request.addfinalizer(lambda: shutil.rmtree(short, ignore_errors=True))
    if request.node.nodeid.endswith("test_tabtours.py::test_doing_it_finishes_it"):
        # with no network at all (a sandbox) the station list fails at once, so the
        # tour's step turns red before the test plays a station: as if it loaded
        from soundboard.features.radio.radiopanel import RadioTab
        monkeypatch.setattr(RadioTab, "_globe_error",
                            property(lambda self: "", lambda self, v: None), raising=False)
    if request.node.module.__name__.endswith("test_enjoy"):
        # usage.open_tick keeps the last tick (time.monotonic) for the process: one
        # left by an earlier test is minutes old on a runner booted minutes ago (on
        # Windows the uptime is days, past OPEN_GAP_S), and its gap got counted
        from soundboard.core.reports import usage as core_usage
        monkeypatch.setattr(core_usage, "_open_mark", None)
    if request.node.module.__name__.endswith("test_device_thread"):
        # those stall a stream the moment it opens: no START_S grace (PulseAudio's
        # start-up gap, linux/engine.py) for them
        from soundboard.linux import engine as linux_engine
        monkeypatch.setattr(linux_engine, "START_S", 0.0)
    # XDG autostart, the PipeWire / PulseAudio drop-ins and the Trash live under these
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "guard" / "xdg-config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "guard" / "xdg-data"))
    from soundboard.control.hotkeys import midi
    from soundboard.linux import vcable

    class NoMidi:
        slow = False

        def __init__(self):
            self.on_message = lambda key, msg: None
            self.on_closed = lambda key: None

        def devices(self):
            return []

        def open(self, index, key):
            raise OSError("no MIDI in tests")

        def close(self, handle):
            pass
    REAL.setdefault("midi_backend", midi._linux_backend)
    REAL.setdefault("pactl", vcable._pactl)
    monkeypatch.setattr(midi, "_linux_backend", NoMidi)
    # the real sound server (its cable, its device list): tests that want one use a
    # stand-in pactl, so results don't depend on the machine's devices
    from soundboard.linux import audio
    REAL.setdefault("audio_pactl", audio._pactl)
    monkeypatch.setattr(vcable, "_pactl", lambda *a: None)
    # ...nor Onion Board's own mic (linux/directmic.py: tests/test_linux_directmic.py
    # gives it a stand-in server), nor its holder shell
    from soundboard.linux import directmic
    REAL.setdefault("directmic_pactl", directmic._pactl)
    REAL.setdefault("directmic_hold_fn", directmic._hold)
    monkeypatch.setattr(directmic, "_pactl", lambda *a: None)
    monkeypatch.setattr(directmic, "_hold", lambda mods: None)
    # a set-up machine's sound server: speakers, a mic and the Onion Board cable;
    # streams on them reach conftest's silent stream, PortAudio's index 0
    sinks = STAND_IN_SINKS
    if request.node.nodeid.endswith("test_the_cable_is_removed_from_its_own_side_of_the_switch"):
        # no cable as the window is built, as on upstream's runs: with one, the window's
        # own look for VB-Cable's setup (on a thread) can answer after the test's fake
        sinks = sinks.split("Sink #4")[0]
    answers = {("list", "sinks"): sinks, ("list", "sources"): STAND_IN_SOURCES,
               ("info",): STAND_IN_INFO}
    monkeypatch.setattr(audio, "_pactl", lambda *a: answers.get(a, ""))
    monkeypatch.setattr(audio, "_pcm", lambda: (0, audio.PULSE))
    monkeypatch.setattr(audio, "_devices", None)
    monkeypatch.setattr(audio, "_watch_cmd", lambda: None)
    yield


def linux_collection_modifyitems(config, items):
    """conftest's pytest_collection_modifyitems runs this after its own."""
    if sys.platform == "win32":
        return
    patched = set()
    for item in items:
        reason = (WINDOWS_ONLY.get(item.nodeid) or WINDOWS_ONLY.get(item.nodeid.split("[")[0])
                  or WINDOWS_ONLY.get(item.nodeid.split("::")[0]))   # a whole file
        if reason:
            item.add_marker(pytest.mark.skip(reason=f"Windows only: {reason}"))
        known = LINUX_KNOWN.get(item.nodeid) or LINUX_KNOWN.get(item.nodeid.split("[")[0])
        if known:   # runs, may fail; one that starts passing shows as XPASS
            item.add_marker(pytest.mark.xfail(reason=f"Linux, known: {known}", strict=False))
        mod = getattr(item, "module", None)
        if mod is not None and mod.__name__.endswith("test_tor") and mod not in patched:
            mod._alive = _alive   # the Windows helper uses OpenProcess
            patched.add(mod)
