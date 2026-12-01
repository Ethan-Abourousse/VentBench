#include "pid.hpp"

#include <exception>
#include <new>

extern "C" {

void* vb_pid_create(double kp, double ki, double kd, double bias, double minimum, double maximum) {
    try {
        return new ventbench::PID(kp, ki, kd, bias, minimum, maximum);
    } catch (const std::exception&) {
        return nullptr;
    }
}

void vb_pid_destroy(void* handle) {
    delete static_cast<ventbench::PID*>(handle);
}

int vb_pid_step(void* handle, double setpoint, double measurement, double dt, double* output) {
    if (!handle || !output) {
        return -1;
    }
    try {
        *output = static_cast<ventbench::PID*>(handle)->step(setpoint, measurement, dt);
        return 0;
    } catch (const std::exception&) {
        return -1;
    }
}

int vb_pid_reset(void* handle) {
    if (!handle) {
        return -1;
    }
    static_cast<ventbench::PID*>(handle)->reset();
    return 0;
}

}
