# shellcheck shell=bash

PCI_ROOT="${PCI_ROOT:-/sys/bus/pci/devices}"

gpu_packages() {
	local device class vendor id kernel
	for device in "$PCI_ROOT"/*; do
		[[ -r "$device/class" ]] || continue
		class="$(<"$device/class")"
		[[ "$class" == 0x03* ]] || continue
		vendor="$(<"$device/vendor")" id="$(<"$device/device")"
		case "$vendor" in
		0x1002) echo mesa vulkan-radeon ;;
		0x8086) echo mesa vulkan-intel intel-media-driver ;;
		0x10de)
			if installed nvidia-utils; then
				:
			elif ((id >= 0x1e00)); then
				echo nvidia-open-dkms nvidia-utils egl-wayland libva-nvidia-driver
				for kernel in /usr/lib/modules/*/pkgbase; do
					[[ -r "$kernel" ]] && echo "$(<"$kernel")-headers"
				done
			else
				# Open kernel modules start at Turing; older cards need a legacy driver only the AUR has.
				echo mesa vulkan-nouveau
			fi
			;;
		*) echo mesa ;;
		esac
	done | tr ' ' '\n' | sort -u
}

# pacman would pick the NVIDIA driver for Steam on any card, as it comes first by name.
steam_drivers() {
	local name matched=false
	for name in vulkan-radeon vulkan-intel nvidia-utils vulkan-nouveau; do
		installed "$name" && echo "lib32-$name" && matched=true
	done
	$matched || printf '%s\n' vulkan-swrast lib32-vulkan-swrast
}
