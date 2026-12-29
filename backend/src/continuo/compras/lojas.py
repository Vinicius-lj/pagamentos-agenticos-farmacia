"""Acesso às farmácias pelo cliente da frente 3. O endereço vem do cadastro do backend."""

import boto3

from continuo.farmacias.cliente import Pedidos, consultar_oferta


class Lojas:
    def __init__(self, sessao=None):
        self._sessao = sessao or boto3.Session()

    def oferta(self, farmacia: dict, sku: str) -> dict | None:
        return consultar_oferta(farmacia["urlBase"], sku)

    def pedidos(self, farmacia: dict) -> Pedidos:
        return Pedidos(farmacia["urlBase"], self._sessao)
