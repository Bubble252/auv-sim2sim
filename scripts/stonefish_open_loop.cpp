#include <BulletDynamics/Dynamics/btRigidBody.h>
#include <BulletSoftBody/btSoftMultiBodyDynamicsWorld.h>
#include <actuators/LinkActuator.h>
#include <core/ConsoleSimulationApp.h>
#include <core/SimulationManager.h>
#include <entities/forcefields/Ocean.h>
#include <entities/forcefields/Uniform.h>
#include <entities/solids/Polyhedron.h>

#include <cmath>
#include <cstdlib>
#include <functional>
#include <iomanip>
#include <iostream>
#include <memory>
#include <sstream>
#include <string>

namespace {
constexpr double density = 1026.0;
constexpr double length = 1.6;
constexpr double diameter = 0.19;
constexpr double cg_depth = 0.02;
constexpr double physics_dt = 0.002;
constexpr double sample_dt = 0.02;

struct Actuators {
    double rudder = 0;
    double plane = 0;
    double rpm = 0;

    void follow(const Actuators& target) {
        rudder += sample_dt * (target.rudder - rudder) / 0.1;
        plane += sample_dt * (target.plane - plane) / 0.1;
        rpm += sample_dt * (target.rpm - rpm) / 1.0;
    }
};

struct HullProfile {
    double pressure_x = 1;
    double pressure_y = 1;
    double friction_x = 1;
    double friction_y = 1;
};

class ActuatorCallback final : public sf::LinkActuator {
public:
    explicit ActuatorCallback(std::function<void()> apply)
        : sf::LinkActuator("REMUS100 actuator forces"), apply_(std::move(apply)) {}

    sf::LinkActuatorType GetLinkActuatorType() const override { return sf::LinkActuatorType::PLUGIN; }
    void Update(sf::Scalar) override { apply_(); }

private:
    std::function<void()> apply_;
};

class Scenario final : public sf::SimulationManager {
public:
    Scenario(std::string mesh, sf::Vector3 position, sf::Quaternion attitude, HullProfile profile,
             sf::Vector3 current)
        : sf::SimulationManager(1.0 / physics_dt, sf::Solver::SI, sf::CollisionFilter::EXCLUSIVE),
          mesh_(std::move(mesh)), initial_(attitude, position), profile_(profile), current_(current) {}

    void BuildScenario() override {
        sf::Fluid water;
        water.name = "seawater";
        water.density = density;
        water.viscosity = 1.308e-3;
        EnableOcean(0, water);
        if (current_.x() != 0 || current_.y() != 0 || current_.z() != 0) {
            GetOcean()->AddVelocityField(std::make_unique<sf::Uniform>(current_));
            GetOcean()->EnableVelocityFields();
        }
        CreateMaterial("hull", density, 0);
        sf::PhysicsSettings settings;
        settings.collisions = false;
        auto hull = std::make_unique<sf::Polyhedron>(
            "REMUS100", settings, mesh_, 1.0, sf::I4(), "hull", "", -1,
            sf::GeometryApproxType::ELLIPSOID);
        const double a = length / 2, b = diameter / 2;
        const double mass = 4.0 / 3 * std::acos(-1.0) * density * a * b * b;
        const double transverse = mass * (a * a + b * b) / 5;
        hull->SetArbitraryPhysicalProperties(mass, sf::Vector3(2 * mass * b * b / 5, transverse, transverse),
                                             sf::Transform(sf::IQ(), sf::Vector3(0, 0, cg_depth)));
        sf::Vector3 pressure, friction;
        hull->GetHydrodynamicCoefficients(pressure, friction);
        pressure.setX(pressure.x() * profile_.pressure_x);
        pressure.setY(pressure.y() * profile_.pressure_y);
        friction.setX(friction.x() * profile_.friction_x);
        friction.setY(friction.y() * profile_.friction_y);
        hull->SetHydrodynamicCoefficients(pressure, friction);
        hull_ = AddSolidEntity(std::move(hull), initial_);
        AddActuator(std::make_unique<ActuatorCallback>([this] { apply(actual); }));
    }

    void SimulationStepCompleted(sf::Scalar) override {}

    Actuators actual;

    bool set_initial_surge(double surge) {
        auto& objects = GetDynamicsWorld()->getCollisionObjectArray();
        for (int index = 0; index < objects.size(); ++index) {
            auto* candidate = btRigidBody::upcast(objects[index]);
            if (candidate && candidate->getInvMass() > 0) {
                if (body_) return false;
                body_ = candidate;
            }
        }
        if (!body_) return false;
        body_->setLinearVelocity(initial_.getBasis() * sf::Vector3(surge, 0, 0));
        return true;
    }

    void apply(const Actuators& actual) {
        const sf::Transform origin = physical_origin();
        const auto nu = origin.getBasis().transpose() * velocity_at_origin(origin);
        // PVS REMUS100 actuator force equations. Stonefish computes hull forces and integrates motion.
        const double revolutions = actual.rpm / 60.0;
        const double advance = revolutions > 0 ? 0.944 * nu.length() / 0.14 * std::abs(revolutions) / 0.6632 : 0;
        const double signed_square = std::abs(revolutions) * revolutions;
        const double thrust = 0.9 * density * std::pow(0.14, 4) * (0.4566 * signed_square + (0.1798 - 0.4566) * advance);
        const double roll = density * std::pow(0.14, 5) * (0.0700 * signed_square + (0.0312 - 0.0700) * advance) / 10;
        const double rudder_gain = density * 0.00665 * 0.5 * (nu.x() * nu.x() + nu.y() * nu.y());
        const double plane_gain = density * 0.00665 * 0.7 * (nu.x() * nu.x() + nu.z() * nu.z());
        const double sway = -rudder_gain * actual.rudder;
        const double heave = -plane_gain * actual.plane;
        const double surge = thrust - rudder_gain * actual.rudder * actual.rudder - plane_gain * actual.plane * actual.plane;
        const sf::Vector3 force(surge, sway, heave);
        const sf::Vector3 moment_at_origin(roll, length / 2 * heave, -length / 2 * sway);
        const sf::Vector3 moment_at_cg = moment_at_origin - sf::Vector3(0, 0, cg_depth).cross(force);
        hull_->ApplyCentralForce(origin.getBasis() * force);
        hull_->ApplyTorque(origin.getBasis() * moment_at_cg);
    }

    void record(const Actuators& actual) {
        const auto pose = physical_origin();
        const auto q = pose.getRotation();
        std::cout << "TRACE " << GetSimulationTime();
        write_vector(pose.getOrigin());
        for (int axis = 0; axis < 4; ++axis) std::cout << ' ' << q[axis];
        write_vector(pose.getBasis().transpose() * velocity_at_origin(pose));
        write_vector(pose.getBasis().transpose() * body_->getAngularVelocity());
        write_vector(GetOcean()->GetFluidVelocity(pose.getOrigin()));
        std::cout << ' ' << actual.rudder << ' ' << actual.plane << ' ' << actual.rpm << std::endl;
    }

private:
    sf::Transform physical_origin() const {
        // Stonefish's GetOTransform uses Bullet's interpolated graphics pose.
        return body_->getCenterOfMassTransform() * hull_->GetCG2OTransform();
    }

    sf::Vector3 velocity_at_origin(const sf::Transform& pose) const {
        const auto offset = pose.getOrigin() - body_->getCenterOfMassPosition();
        return body_->getVelocityInLocalPoint(offset);
    }

    static void write_vector(const sf::Vector3& vector) {
        std::cout << ' ' << vector.x() << ' ' << vector.y() << ' ' << vector.z();
    }

    std::string mesh_;
    sf::Transform initial_;
    HullProfile profile_;
    sf::Vector3 current_;
    sf::SolidEntity* hull_ = nullptr;
    btRigidBody* body_ = nullptr;
};

class App final : public sf::ConsoleSimulationApp {
public:
    using sf::ConsoleSimulationApp::ConsoleSimulationApp;
    using sf::ConsoleSimulationApp::Init;
    using sf::ConsoleSimulationApp::CleanUp;
};
}  // namespace

int main(int argc, char** argv) {
    HullProfile profile;
    if (argc == 6) {
        double* parameters[] = {&profile.pressure_x, &profile.pressure_y,
                                &profile.friction_x, &profile.friction_y};
        for (int i = 2; i < argc; ++i) {
            char* end = nullptr;
            const double value = std::strtod(argv[i], &end);
            if (end == argv[i] || *end || !std::isfinite(value) || value <= 0) return 2;
            *parameters[i - 2] = value;
        }
    } else if (argc != 2) {
        return 2;
    }

    std::string initial_state;
    if (!std::getline(std::cin, initial_state)) return 2;
    std::istringstream input(initial_state);
    double north, east, down, yaw, surge;
    if (!(input >> north >> east >> down >> yaw >> surge)) return 2;
    double pitch = 0, roll = 0;
    double current_north = 0, current_east = 0, current_down = 0;
    input >> std::ws;
    if (!input.eof()) {
        if (!(input >> pitch >> roll)) return 2;
        input >> std::ws;
        if (!input.eof()) {
            if (!(input >> current_north >> current_east >> current_down)) return 2;
            input >> std::ws;
            if (!input.eof()) return 2;
        }
    }
    const sf::Quaternion attitude(yaw, pitch, roll);
    auto scenario = std::make_unique<Scenario>(
        argv[1], sf::Vector3(north, east, down), attitude, profile,
        sf::Vector3(current_north, current_east, current_down));
    auto* simulation = scenario.get();
    App app("REMUS100 open loop", ".", std::move(scenario));
    app.Init();
    simulation->ResumeSimulation();
    if (!simulation->set_initial_surge(surge)) return 3;

    std::cout << std::setprecision(17);
    Actuators target;
    simulation->record(simulation->actual);
    while (std::cin >> target.rudder >> target.plane >> target.rpm) {
        for (int substep = 0; substep < 10; ++substep) {
            simulation->StepSimulation(physics_dt);
        }
        simulation->actual.follow(target);
        simulation->record(simulation->actual);
    }
    app.CleanUp();
    return std::cin.eof() ? 0 : 2;
}
