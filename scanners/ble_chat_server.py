import asyncio
import uuid
from typing import Callable, Optional

try:
    from winrt.windows.devices.bluetooth.genericattributeprofile import (
        GattServiceProvider,
        GattLocalCharacteristicParameters,
        GattCharacteristicProperties,
        GattWriteOption,
    )
    from winrt.windows.devices.bluetooth import BluetoothAdapter
    from winrt.windows.storage.streams import DataReader, DataWriter
    WINRT_AVAILABLE = True
except ImportError:
    WINRT_AVAILABLE = False


# UUIDs para o Serviço de Chat BLE (Nordic UART Service compatível)
CHAT_SERVICE_UUID = uuid.UUID("6E400001-B5A3-F393-E0A9-E50E24DCCA9E")
CHAT_WRITE_CHAR_UUID = uuid.UUID("6E400002-B5A3-F393-E0A9-E50E24DCCA9E")
CHAT_NOTIFY_CHAR_UUID = uuid.UUID("6E400003-B5A3-F393-E0A9-E50E24DCCA9E")


class BleChatServer:
    def __init__(self, broadcast_callback: Callable[[str, str], None]):
        self.broadcast_callback = broadcast_callback
        self.provider: Optional[GattServiceProvider] = None
        self.write_characteristic = None
        self.notify_characteristic = None
        self.running = False

    async def start(self):
        if not WINRT_AVAILABLE:
            print("❌ WinRT não disponível. BLE Chat Server desativado.")
            return

        try:
            adapter = await BluetoothAdapter.get_default_async()
            if not adapter or not adapter.is_low_energy_supported:
                print("❌ Hardware Bluetooth não suporta BLE GATT Server.")
                return

            # Cria o serviço GATT
            service_result = await GattServiceProvider.create_async(CHAT_SERVICE_UUID)
            if service_result.error != 0:
                print(f"❌ Erro ao criar serviço GATT: {service_result.error}")
                return

            self.provider = service_result.service_provider

            # Característica de ESCRITA (celular escreve aqui)
            write_params = GattLocalCharacteristicParameters()
            write_params.user_description = "Chat Write Channel"
            write_params.characteristic_properties = (
                GattCharacteristicProperties.WRITE | 
                GattCharacteristicProperties.WRITE_WITHOUT_RESPONSE
            )

            write_result = await self.provider.service.create_characteristic_async(
                CHAT_WRITE_CHAR_UUID, write_params
            )
            if write_result.error != 0:
                print(f"❌ Erro ao criar característica de escrita: {write_result.error}")
                return

            self.write_characteristic = write_result.characteristic
            self.write_characteristic.add_write_requested(self._on_write_requested)

            # Característica de NOTIFICAÇÃO (servidor envia para celular)
            notify_params = GattLocalCharacteristicParameters()
            notify_params.user_description = "Chat Notify Channel"
            notify_params.characteristic_properties = (
                GattCharacteristicProperties.NOTIFY | 
                GattCharacteristicProperties.READ
            )

            notify_result = await self.provider.service.create_characteristic_async(
                CHAT_NOTIFY_CHAR_UUID, notify_params
            )
            if notify_result.error != 0:
                print(f"❌ Erro ao criar característica de notificação: {notify_result.error}")
                return

            self.notify_characteristic = notify_result.characteristic

            # Inicia advertising (sem parâmetros customizados)
            self.provider.start_advertising()
            self.running = True
            print("SERVIDOR BLE CHAT REAL ATIVO!")
            print(f"   Service UUID: {CHAT_SERVICE_UUID}")
            print(f"   Write Char:   {CHAT_WRITE_CHAR_UUID}")
            print(f"   Notify Char:  {CHAT_NOTIFY_CHAR_UUID}")
            print("   Visível no nRF Connect como 'RF-SLAM Chat'")

        except Exception as e:
            print(f"ERRO ao iniciar BLE Chat Server: {e}")

    def _on_write_requested(self, sender, args):
        """Callback quando celular escreve na característica via Bluetooth real"""
        deferral = args.get_deferral()
        request = args.get_request_async().get_results()

        try:
            reader = DataReader.from_buffer(request.value)
            raw_message = reader.read_string(request.value.length)
            print("MENSAGEM VIA RADIO BLUETOOTH REAL RECEBIDA:", raw_message)

            # Envia para o painel web via callback
            asyncio.run_coroutine_threadsafe(
                self.broadcast_callback(raw_message, "Dispositivo_Bluetooth_Real"),
                asyncio.get_event_loop()
            )

            # Resposta se necessário
            if request.option == GattWriteOption.WRITE_WITH_RESPONSE:
                args.respond()

        except Exception as e:
            print(f"❌ Erro ao processar write BLE: {e}")
        finally:
            deferral.complete()

    async def send_to_device(self, message: str):
        """Envia mensagem para o celular conectado via notificação BLE"""
        if not self.running or not self.notify_characteristic:
            return

        try:
            writer = DataWriter()
            writer.write_string(message)
            buffer = writer.detach_buffer()
            await self.notify_characteristic.notify_value_async(buffer)
            print("Notificacao BLE enviada:", message)
        except Exception as e:
            print(f"❌ Erro ao notificar BLE: {e}")

    def stop(self):
        if self.provider and self.running:
            self.provider.stop_advertising()
            self.running = False
            print("BLE Chat Server parado")


# Factory function
async def create_ble_chat_server(broadcast_callback: Callable[[str, str], None]) -> Optional[BleChatServer]:
    server = BleChatServer(broadcast_callback)
    await server.start()
    return server if server.running else None