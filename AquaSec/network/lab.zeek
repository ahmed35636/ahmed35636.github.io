@load base/protocols/modbus
@load policy/tuning/json-logs

event zeek_init() &priority=5
    {
    Analyzer::register_for_port(Analyzer::ANALYZER_MODBUS, 1502/tcp);
    }
