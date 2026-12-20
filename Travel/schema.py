import graphene

import Travelapp.schema


class Query(Travelapp.schema.Query, graphene.ObjectType):
    pass


class Mutation(Travelapp.schema.Mutation, graphene.ObjectType):
    pass


schema = graphene.Schema(query=Query, mutation=Mutation)
