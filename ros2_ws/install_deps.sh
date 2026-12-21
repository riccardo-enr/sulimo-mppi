#!/usr/bin/env bash
# ROS 2 and what the workspace needs: Humble on Ubuntu 22.04, Jazzy on 24.04. Run once, as root, with internet:
#     sudo bash ros2_ws/install_deps.sh            the laptop or WSL2, with the simulator's packages (Gazebo Harmonic itself is
#                                                  expected to be there already: gz-harmonic, packages.osrfoundation.org)
#     sudo bash install_deps.sh --jetson           a drone's Jetson (JetPack 6.2): no Gazebo, and NVIDIA's OpenCV left alone.
#                                                  After onboard/provision.sh, before the first ./sync-drone.sh push
set -euo pipefail
JETSON=0
case "${1:-}" in
	"") ;;
	--jetson) JETSON=1 ;;
	*) sed -n '2,6p' "$0"; exit 2 ;;
esac
# Ubuntu's OpenCV over NVIDIA's breaks the camera and the detectors, so a Jetson without the option is refused
[ "$JETSON" = 1 ] || [ ! -e /etc/nv_tegra_release ] || { echo "this is a Jetson: sudo bash $0 --jetson"; exit 1; }
[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }
codename=$(sed -n 's/^VERSION_CODENAME=//p' /etc/os-release)
case "$codename" in
	jammy) distro=humble; ros_gz=ros-humble-ros-gzharmonic ;;    # Humble's own ros_gz is built for an older Gazebo
	noble) distro=jazzy; ros_gz=ros-jazzy-ros-gz ;;              # Jazzy's is built for Harmonic
	*) echo "Ubuntu 22.04 (jammy) or 24.04 (noble) expected, this is $codename"; exit 1 ;;
esac
[ "$JETSON" = 0 ] || [ "$codename" = jammy ] || { echo "--jetson: JetPack 6 (Ubuntu 22.04) expected, this is $codename"; exit 1; }

# an earlier interrupted install leaves dpkg half-configured, and apt then refuses everything
dpkg --configure -a
apt-get -f install -y

apt-get update
apt-get install -y curl gnupg lsb-release software-properties-common
add-apt-repository -y universe

key=/usr/share/keyrings/ros-archive-keyring.gpg
[ -f "$key" ] || curl -sSL https://raw.githubusercontent.com/ros/rosdistro/master/ros.key -o "$key"
echo "deb [arch=$(dpkg --print-architecture) signed-by=$key] http://packages.ros.org/ros2/ubuntu $codename main" \
	> /etc/apt/sources.list.d/ros2.list

if [ "$JETSON" = 0 ]; then
	gzkey=/usr/share/keyrings/pkgs-osrf-archive-keyring.gpg
	[ -f "$gzkey" ] || curl -sSL https://packages.osrfoundation.org/gazebo.gpg -o "$gzkey"
	[ -f /etc/apt/sources.list.d/gazebo-stable.list ] || \
		echo "deb [arch=$(dpkg --print-architecture) signed-by=$gzkey] http://packages.osrfoundation.org/gazebo/ubuntu-stable $codename main" \
		> /etc/apt/sources.list.d/gazebo-stable.list
fi

apt-get update
# what the build and a flight need: a failure here ends the script
apt-get install -y \
	"ros-$distro-ros-base" \
	"ros-$distro-rclcpp-components" \
	"ros-$distro-tf2-ros" \
	"ros-$distro-rosbag2" "ros-$distro-rosbag2-storage-default-plugins" \
	"ros-$distro-launch-testing" "ros-$distro-launch-testing-ament-cmake" \
	python3-colcon-common-extensions python3-rosdep \
	libyaml-cpp-dev libgstreamer1.0-dev libgstreamer-plugins-base1.0-dev liblapack3
if [ "$JETSON" = 1 ]; then
	# not cv-bridge: it depends on Ubuntu's libopencv (4.5) and python3-opencv, and nothing here uses it
	apt-get install -y ffmpeg
else
	apt-get install -y "ros-$distro-cv-bridge" libopencv-dev \
		"$ros_gz" python3-gz-transport13 python3-gz-msgs10
fi
# only for watching a graph live
apt-get install -y "ros-$distro-foxglove-bridge" || echo "!! no ros-$distro-foxglove-bridge: a graph runs without it"

echo
[ "$JETSON" = 0 ] || echo "OpenCV headers: $(pkg-config --modversion opencv4 2>/dev/null || echo MISSING) (NVIDIA's 4.8.0 expected: onboard/provision.sh)"
echo "done: ROS 2 in /opt/ros/$distro. Build the workspace with ros2_ws/build.sh"
