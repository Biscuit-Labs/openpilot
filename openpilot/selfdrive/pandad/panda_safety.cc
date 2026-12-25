#include "selfdrive/pandad/pandad.h"
#include "selfdrive/pandad/preap_pedal_wire.h"
#include "openpilot/cereal/messaging/messaging.h"
#include "common/swaglog.h"
#include "opendbc/safety/modes/honda_insight_gas_offset.h"
#include "openpilot/starpilot/car/honda/aol_policy.h"

void PandaSafety::observeHealth(const health_t &health) {
  using Mode = cereal::CarParams::SafetyModel;
  if (pandas_.size() != 1 || pandas_[0]->hw_type != cereal::PandaState::PandaType::CUATRO) return;
  // Uptime is in whole seconds. An early reset can return to boot SILENT
  // without a decreasing counter. Ordinary repeated 10 Hz samples, faults
  // and heartbeat loss must not restage a configured profile.
  const bool boot_silent = health.uptime_pkt <= 1U && health.safety_mode_pkt == static_cast<uint8_t>(Mode::SILENT);
  const bool early_reset = insight_offset_requested_ && boot_silent && !early_silent_ &&
                           health.faults_pkt == 0U && (health.flags_pkt & HEALTH_FLAG_HEARTBEAT_LOST) == 0U;
  if ((last_uptime_ && health.uptime_pkt < *last_uptime_) || early_reset) {
    pandas_[0]->up_to_date();
    if (insight_offset_requested_) {
      insight_firmware_refused_ = false;
      initialized_ = false;
      safety_configured_ = false;
    }
  } else if (insight_firmware_refused_ && health.safety_mode_pkt != static_cast<uint8_t>(Mode::NO_OUTPUT) &&
             health.safety_mode_pkt != static_cast<uint8_t>(Mode::SILENT)) {
    // The previous NO_OUTPUT write did not take effect.
    pandas_[0]->set_safety_model(Mode::NO_OUTPUT, 0U);
  }
  early_silent_ = insight_offset_requested_ && boot_silent;
  last_uptime_ = health.uptime_pkt;
}

void PandaSafety::configureSafetyMode(bool is_onroad) {
  // An incompatible image cannot recover by re-reading CarParams at 10 Hz.
  // Stay in NO_OUTPUT until a new boot or offroad transition.
  if (is_onroad && insight_firmware_refused_) return;
  // A Card restart/config change or native reset withdraws before any restage.
  if (is_onroad && safety_configured_ && preap_pedal_words_ &&
      (read_preap_pedal_capsule(params_.getParamPath("TeslaPreAPPedalStartup")) != preap_pedal_capsule_ ||
       params_.get("CarParams") != preap_pedal_cp_bytes_ || pandas_.size() != 1 ||
       !pandas_[0]->matches_preap_pedal(*preap_pedal_words_))) {
    for (auto *panda : pandas_) panda->set_safety_model(cereal::CarParams::SafetyModel::NO_OUTPUT, 0U);
    safety_configured_ = false;
    preap_pedal_words_.reset();
  }
  if (is_onroad && !safety_configured_) {
    updateMultiplexingMode();

    auto car_params = fetchCarParams();
    if (!car_params.empty()) {
      LOGW("got %lu bytes CarParams", car_params.size());
      safety_configured_ = setSafetyMode(car_params);
    }
  } else if (!is_onroad) {
    insight_offset_requested_ = false;
    insight_firmware_refused_ = false;
    early_silent_ = false;
    initialized_ = false;
    safety_configured_ = false;
    log_once_ = false;
    preap_pedal_words_.reset();
    preap_pedal_capsule_.clear();
    preap_pedal_cp_bytes_.clear();
  }
}

void PandaSafety::updateMultiplexingMode() {
  // Initialize to ELM327 without OBD multiplexing for initial fingerprinting
  if (!initialized_) {
    prev_obd_multiplexing_ = false;
    for (auto *panda : pandas_) panda->set_safety_model(cereal::CarParams::SafetyModel::ELM327, 1U);
    initialized_ = true;
  }

  // Switch between multiplexing modes based on the OBD multiplexing request
  bool obd_multiplexing_requested = params_.getBool("ObdMultiplexingEnabled");
  if (obd_multiplexing_requested != prev_obd_multiplexing_) {
    for (size_t i = 0; i < pandas_.size(); ++i) {
      const uint16_t safety_param = (i > 0 || !obd_multiplexing_requested) ? 1U : 0U;
      pandas_[i]->set_safety_model(cereal::CarParams::SafetyModel::ELM327, safety_param);
    }
    prev_obd_multiplexing_ = obd_multiplexing_requested;
    params_.putBool("ObdMultiplexingChanged", true);
  }
}

std::string PandaSafety::fetchCarParams() {
  if (!params_.getBool("FirmwareQueryDone")) {
    return {};
  }

  if (!log_once_) {
    LOGW("Finished FW query, Waiting for params to set safety model");
    log_once_ = true;
  }

  if (!params_.getBool("ControlsReady")) {
    return {};
  }
  return params_.get("CarParams");
}

bool PandaSafety::setSafetyMode(const std::string &params_string) {
  AlignedBuffer aligned_buf;
  capnp::FlatArrayMessageReader cmsg(aligned_buf.align(params_string.data(), params_string.size()));
  cereal::CarParams::Reader car_params = cmsg.getRoot<cereal::CarParams>();

  auto safety_configs = car_params.getSafetyConfigs();
  uint16_t alternative_experience = car_params.getAlternativeExperience();
  // Mirror the Insight startup selection. Older firmware can echo an unknown
  // parameter without implementing its checks. Bit 9 alone also marks MDX TJA.
  using Mode = cereal::CarParams::SafetyModel;
  constexpr uint32_t INSIGHT_GAS_OFFSET = 1048576U;
  constexpr uint32_t MEPS_ANGLE_MODE = 262144U;
  constexpr uint32_t BOSCH = 4U;
  constexpr uint32_t OTHER_BOSCH = 2U | 8U | 128U | 512U;  // alt brake, radarless, CAN FD, alt radar
  const bool selected = car_params.getBrand() == "honda" && (car_params.getFlags() & INSIGHT_GAS_OFFSET) != 0U;
  insight_offset_requested_ = selected;
  for (auto sc : safety_configs) {
    if (sc.getSafetyModel() != Mode::HONDA_BOSCH) continue;
    const auto base = honda_param_without_angle(sc.getSafetyParam());
    if (base == (2U | HONDA_INSIGHT_GAS_OFFSET_FLAG) || base == (2082U | HONDA_INSIGHT_GAS_OFFSET_FLAG)) {
      insight_offset_requested_ = true;
    }
  }
  if (insight_offset_requested_ &&
      (!selected || car_params.getCarFingerprint() != "HONDA_INSIGHT" || car_params.getFuzzyFingerprint() ||
       car_params.getFingerprintSource() == cereal::CarParams::FingerprintSource::FIXED ||
       !car_params.getOpenpilotLongitudinalControl() || car_params.getPassive() || car_params.getPcmCruise() ||
       car_params.getDashcamOnly() || car_params.getNotCar() || (car_params.getFlags() & (BOSCH | OTHER_BOSCH)) != BOSCH ||
       pandas_.size() != 1 || !pandas_[0]->insight_gas_offset_supported || safety_configs.size() != 1 ||
       safety_configs[0].getSafetyModel() != Mode::HONDA_BOSCH ||
       ((car_params.getFlags() & MEPS_ANGLE_MODE) != 0U) != ((safety_configs[0].getSafetyParam() & 0x1000U) != 0U) ||
       !honda_insight_gas_offset_config(safety_configs[0].getSafetyParam(), alternative_experience))) {
    LOGE("Insight gas offset refused: incompatible vehicle, safety configuration or firmware");
    insight_firmware_refused_ = pandas_.size() == 1 && pandas_[0]->hw_type == cereal::PandaState::PandaType::CUATRO &&
                                !pandas_[0]->insight_gas_offset_supported;
    for (auto *panda : pandas_) panda->set_safety_model(Mode::NO_OUTPUT, 0U);
    return false;
  }

  const bool pedal = car_params.getBrand() == "tesla" && car_params.getCarFingerprint() == "TESLA_MODEL_S_PREAP" &&
    car_params.getOpenpilotLongitudinalControl() && !preap_no_pedal_startup(car_params);
  std::optional<PreapPedalWords> pedal_words;
  std::string pedal_capsule;
  if (pedal) {
    pedal_capsule = read_preap_pedal_capsule(params_.getParamPath("TeslaPreAPPedalStartup"));
    pedal_words = preap_pedal_words(pedal_capsule, params_string, car_params);
    if (pandas_.size() != 1 || !pedal_words) {
      for (auto *panda : pandas_) panda->set_safety_model(cereal::CarParams::SafetyModel::NO_OUTPUT, 0U);
      return false;
    }
  }


  alternative_experience_ = alternative_experience;
  safety_config_count_ = safety_configs.size();
  safety_slots_.clear();
  for (size_t i = 0; i < pandas_.size(); ++i) {
    auto model = cereal::CarParams::SafetyModel::SILENT;
    uint16_t param = 0U;
    if (i < safety_configs.size()) {
      model = safety_configs[i].getSafetyModel();
      param = safety_configs[i].getSafetyParam();
    }
    safety_slots_.emplace_back(model, param);
    LOGW("Panda %zu: setting safety model: %d, param: %d, alternative experience: %d", i, (int)model, param, alternative_experience);
    pandas_[i]->set_alternative_experience(alternative_experience);
    if (pedal && !pandas_[i]->stage_preap_pedal(*pedal_words)) {
      pandas_[i]->set_safety_model(cereal::CarParams::SafetyModel::NO_OUTPUT, 0U);
      return false;
    }
    pandas_[i]->set_safety_model(model, param);
    if (pedal && !pandas_[i]->matches_preap_pedal(*pedal_words)) {
      pandas_[i]->set_safety_model(cereal::CarParams::SafetyModel::NO_OUTPUT, 0U);
      return false;
    }
  }
  preap_pedal_words_ = pedal_words;
  preap_pedal_capsule_ = pedal ? pedal_capsule : std::string();
  preap_pedal_cp_bytes_ = pedal ? params_string : std::string();
  lightning_combined_aol_ = pandas_.size() == 1 && safety_config_count_ == 1 &&
      car_params.getCarFingerprint() == "FORD_F_150_LIGHTNING_MK1" &&
      car_params.getOpenpilotLongitudinalControl() && alternative_experience_ == 32U;
  return true;
}

Panda *PandaSafety::aolOwner() {
  if (pandas_.size() == 1) return pandas_[0];
  if (pandas_.size() != 2 || !safety_configured_ || safety_config_count_ != pandas_.size() ||
      safety_slots_.size() != pandas_.size()) return nullptr;
  if (pandas_[0]->hw_serial().empty() || pandas_[1]->hw_serial().empty() ||
      pandas_[0]->hw_serial() == pandas_[1]->hw_serial()) return nullptr;
  Panda *owner = nullptr;
  for (size_t i = 0; i < pandas_.size(); ++i) {
    auto *panda = pandas_[i];
    if (!panda->connected() || !panda->comms_healthy()) return nullptr;
    const auto health = panda->get_state();
    if (!health || health->alternative_experience_pkt != alternative_experience_) return nullptr;
    const auto [model, param] = safety_slots_[i];
    const bool passive = model == cereal::CarParams::SafetyModel::NO_OUTPUT || model == cereal::CarParams::SafetyModel::SILENT;
    if (passive) {
      if (param != 0U || (health->safety_mode_pkt != (uint8_t)cereal::CarParams::SafetyModel::NO_OUTPUT &&
           health->safety_mode_pkt != (uint8_t)cereal::CarParams::SafetyModel::SILENT) ||
          health->safety_param_pkt != 0U || (health->flags_pkt & HEALTH_FLAG_CONTROLS_ALLOWED) != 0U) return nullptr;
    } else {
      if (owner != nullptr || health->safety_mode_pkt != (uint8_t)model || health->safety_param_pkt != param) return nullptr;
      owner = panda;
    }
  }
  return owner;
}

bool PandaSafety::aolStatusMatches(Panda *owner, const aol_safety_health_t &status) const {
  if (pandas_.size() == 1) return owner == pandas_[0];
  if (pandas_.size() != 2 || safety_config_count_ != pandas_.size() || safety_slots_.size() != pandas_.size()) return false;
  for (size_t i = 0; i < pandas_.size(); ++i) {
    if (pandas_[i] == owner) {
      return status.safety_mode == (uint8_t)safety_slots_[i].first && status.safety_param == safety_slots_[i].second;
    }
  }
  return false;
}
