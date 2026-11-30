"""Delete this demo's tracked Foundry resources after explicit confirmation."""

from azure.ai.projects import AIProjectClient
from azure.core.exceptions import ResourceNotFoundError
from azure.identity import DefaultAzureCredential
from openai import NotFoundError

from comun import cargar_estado, configuracion, ejecutar, guardar_estado


def main():
    endpoint, _, nombre = configuracion()
    estado = cargar_estado(endpoint)
    if estado.get("agent_name") and estado["agent_name"] != nombre:
        raise ValueError("AGENT_NAME does not match the agent in estado.json. Nothing was deleted.")
    conversation_ids = estado.get("conversation_ids", [])
    if not isinstance(conversation_ids, list) or not all(
        isinstance(conversation_id, str) and conversation_id
        for conversation_id in conversation_ids
    ):
        raise ValueError("conversation_ids in estado.json must be a list of non-empty IDs.")
    for clave in ("vector_store_id", "file_id"):
        if estado.get(clave) is not None and (
            not isinstance(estado[clave], str) or not estado[clave]
        ):
            raise ValueError(f"{clave} in estado.json must be a non-empty ID.")

    versiones = []
    with (
        DefaultAzureCredential() as credencial,
        AIProjectClient(endpoint=endpoint, credential=credencial) as proyecto,
        proyecto.get_openai_client() as cliente,
    ):
        if estado.get("agent_name") == nombre:
            versiones = [
                version for version in proyecto.agents.list_versions(agent_name=nombre)
                if (version.metadata or {}).get("demo_config")
            ]

        operaciones = [
            (
                f"Agent version: {nombre} / {version.version}",
                lambda version=version: proyecto.agents.delete_version(
                    agent_name=nombre, agent_version=version.version,
                ),
                (ResourceNotFoundError,),
            )
            for version in versiones
        ]
        operaciones.extend(
            (f"Conversation: {conversation_id}",
             lambda conversation_id=conversation_id: cliente.conversations.delete(conversation_id),
             (NotFoundError,))
            for conversation_id in conversation_ids
        )
        if estado.get("vector_store_id"):
            operaciones.append((
                f"Vector Store: {estado['vector_store_id']}",
                lambda: cliente.vector_stores.delete(estado["vector_store_id"]),
                (NotFoundError,),
            ))
        if estado.get("file_id"):
            operaciones.append((
                f"Uploaded file: {estado['file_id']}",
                lambda: cliente.files.delete(estado["file_id"]),
                (NotFoundError,),
            ))

        print("Foundry resources selected for deletion:")
        print("Agent versions are included only when their remote metadata has demo_config.")
        if operaciones:
            for descripcion, _, _ in operaciones:
                print(f"- {descripcion}")
        else:
            print("- No tracked demo resources found.")
        if not operaciones:
            return

        confirmacion = input("\nType BORRAR to permanently delete these resources: ").strip()
        if confirmacion != "BORRAR":
            print("Cancelled. No Foundry resources were deleted.")
            return

        for descripcion, eliminar, errores_ausente in operaciones:
            try:
                eliminar()
            except errores_ausente:
                print(f"Already absent: {descripcion}")
            else:
                print(f"Deleted: {descripcion}")

    guardar_estado({"project_endpoint": endpoint})
    print("Demo state reset. You can run 02_documento.py to start again.")


if __name__ == "__main__":
    ejecutar(main)
